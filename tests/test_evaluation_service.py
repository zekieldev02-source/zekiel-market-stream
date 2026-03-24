"""Tests for evaluation_service — exit condition logic.

Covers:
- TP hit (price >= entry * multiplier)
- Exit MC hit (current_mc >= target)
- No exit condition → None returned
- Priority: TP is checked before exit MC
"""

import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.core.constants import CLOSE_REASON_EXIT_MC, CLOSE_REASON_STOP_LOSS, CLOSE_REASON_TP
from app.schemas.market_data import MarketData
from app.schemas.open_position import OpenPosition
from app.services.evaluation_service import evaluate


def _position(**kw) -> OpenPosition:
    return OpenPosition(
        id=kw.get("id", uuid.uuid4()),
        user_id=kw.get("user_id", uuid.uuid4()),
        token_address=kw.get("token_address", "TOKEN123456789012345678901234"),
        token_symbol=kw.get("token_symbol", "TEST"),
        entry_price=kw.get("entry_price", Decimal("0.00010")),
        amount=kw.get("amount", Decimal("0.5")),
        quantity=kw.get("quantity", Decimal("5000")),
        take_profit_multiplier=kw.get("take_profit_multiplier", None),
        stop_loss_multiplier=kw.get("stop_loss_multiplier", None),
        entry_market_cap=kw.get("entry_market_cap", None),
        exit_market_cap_target=kw.get("exit_market_cap_target", None),
        opened_at=kw.get("opened_at", datetime.now(timezone.utc)),
        status=kw.get("status", "OPEN"),
    )


def _market(price: str, market_cap: str | None = None) -> MarketData:
    return MarketData(
        token_address="TOKEN123456789012345678901234",
        price=Decimal(price),
        market_cap=Decimal(market_cap) if market_cap is not None else None,
        updated_at=datetime.now(timezone.utc),
    )


class TestTPHit:
    def test_price_above_tp_triggers_close(self):
        pos = _position(entry_price=Decimal("0.00010"), take_profit_multiplier=Decimal("2.0"))
        decision = evaluate(pos, _market("0.00021"))
        assert decision is not None
        assert decision.close_reason == CLOSE_REASON_TP

    def test_price_exactly_at_tp_triggers_close(self):
        pos = _position(entry_price=Decimal("0.00010"), take_profit_multiplier=Decimal("2.0"))
        decision = evaluate(pos, _market("0.00020"))
        assert decision is not None
        assert decision.close_reason == CLOSE_REASON_TP

    def test_price_below_tp_no_close(self):
        pos = _position(entry_price=Decimal("0.00010"), take_profit_multiplier=Decimal("2.0"))
        decision = evaluate(pos, _market("0.00019"))
        assert decision is None

    def test_tp_1_5x_hit(self):
        pos = _position(entry_price=Decimal("0.00100"), take_profit_multiplier=Decimal("1.5"))
        decision = evaluate(pos, _market("0.00150"))
        assert decision is not None
        assert decision.close_reason == CLOSE_REASON_TP

    def test_no_tp_multiplier_skips_tp_check(self):
        pos = _position(entry_price=Decimal("0.00010"), take_profit_multiplier=None)
        decision = evaluate(pos, _market("9.99999"))
        assert decision is None

    def test_tp_decision_contains_exit_price(self):
        pos = _position(entry_price=Decimal("0.00010"), take_profit_multiplier=Decimal("2.0"))
        market = _market("0.00025", "500000")
        decision = evaluate(pos, market)
        assert decision.exit_price == Decimal("0.00025")
        assert decision.exit_market_cap == Decimal("500000")


class TestExitMCHit:
    def test_mc_above_target_triggers_close(self):
        pos = _position(exit_market_cap_target=Decimal("1000000"))
        decision = evaluate(pos, _market("0.00001", "1500000"))
        assert decision is not None
        assert decision.close_reason == CLOSE_REASON_EXIT_MC

    def test_mc_exactly_at_target_triggers_close(self):
        pos = _position(exit_market_cap_target=Decimal("1000000"))
        decision = evaluate(pos, _market("0.00001", "1000000"))
        assert decision is not None
        assert decision.close_reason == CLOSE_REASON_EXIT_MC

    def test_mc_below_target_no_close(self):
        pos = _position(exit_market_cap_target=Decimal("1000000"))
        decision = evaluate(pos, _market("0.00001", "999999"))
        assert decision is None

    def test_mc_none_skips_exit_mc_check(self):
        pos = _position(exit_market_cap_target=Decimal("1000000"))
        decision = evaluate(pos, _market("0.00001", None))
        assert decision is None

    def test_no_exit_mc_target_skips_check(self):
        pos = _position(exit_market_cap_target=None)
        decision = evaluate(pos, _market("0.00001", "99999999"))
        assert decision is None


class TestStopLossHit:
    def test_price_below_sl_triggers_close(self):
        pos = _position(entry_price=Decimal("0.00100"), stop_loss_multiplier=Decimal("0.5"))
        decision = evaluate(pos, _market("0.00049"))
        assert decision is not None
        assert decision.close_reason == CLOSE_REASON_STOP_LOSS

    def test_price_exactly_at_sl_triggers_close(self):
        pos = _position(entry_price=Decimal("0.00100"), stop_loss_multiplier=Decimal("0.5"))
        decision = evaluate(pos, _market("0.00050"))
        assert decision is not None
        assert decision.close_reason == CLOSE_REASON_STOP_LOSS

    def test_price_above_sl_no_close(self):
        pos = _position(entry_price=Decimal("0.00100"), stop_loss_multiplier=Decimal("0.5"))
        decision = evaluate(pos, _market("0.00051"))
        assert decision is None

    def test_no_sl_multiplier_skips_check(self):
        pos = _position(entry_price=Decimal("0.00100"), stop_loss_multiplier=None)
        decision = evaluate(pos, _market("0.00001"))
        assert decision is None

    def test_sl_25_percent(self):
        pos = _position(entry_price=Decimal("0.00100"), stop_loss_multiplier=Decimal("0.25"))
        decision = evaluate(pos, _market("0.00025"))
        assert decision is not None
        assert decision.close_reason == CLOSE_REASON_STOP_LOSS


class TestTPTakesPriorityOverExitMC:
    def test_tp_and_mc_both_hit_returns_tp(self):
        pos = _position(
            entry_price=Decimal("0.00010"),
            take_profit_multiplier=Decimal("2.0"),
            exit_market_cap_target=Decimal("1000000"),
        )
        decision = evaluate(pos, _market("0.00025", "2000000"))
        assert decision is not None
        assert decision.close_reason == CLOSE_REASON_TP


class TestNoExitCondition:
    def test_no_conditions_returns_none(self):
        pos = _position(take_profit_multiplier=None, exit_market_cap_target=None)
        decision = evaluate(pos, _market("0.00050", "5000000"))
        assert decision is None

    def test_position_id_in_decision(self):
        pos_id = uuid.uuid4()
        pos = _position(id=pos_id, entry_price=Decimal("0.00010"), take_profit_multiplier=Decimal("2.0"))
        decision = evaluate(pos, _market("0.00021"))
        assert decision.position_id == pos_id
