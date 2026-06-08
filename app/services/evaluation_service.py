import logging
from decimal import Decimal

from app.core.constants import CLOSE_REASON_EXIT_MC, CLOSE_REASON_STOP_LOSS, CLOSE_REASON_TP
from app.schemas.close_position import CloseDecision
from app.schemas.market_data import MarketData
from app.schemas.open_position import OpenPosition

_logger = logging.getLogger(__name__)


def evaluate(position: OpenPosition, market_data: MarketData) -> CloseDecision | None:
    """Returns a CloseDecision if an exit condition is met, otherwise None.

    Conditions evaluated in order:
    1. TP hit: current_price >= entry_price * take_profit_multiplier
    2. Exit MC hit: current_market_cap >= exit_market_cap_target
       (skipped if market_cap is absent from the cache)
    """
    current_price = market_data.price
    current_mc = market_data.market_cap

    if position.take_profit_multiplier and position.take_profit_multiplier > 0:
        tp_price = position.entry_price * position.take_profit_multiplier
        if current_price >= tp_price:
            _logger.info(
                "TP hit: position=%s token=%s current=%.10f tp=%.10f",
                position.id,
                position.token_address[:8],
                float(current_price),
                float(tp_price),
            )
            return CloseDecision(
                position_id=position.id,
                close_reason=CLOSE_REASON_TP,
                exit_price=current_price,
                exit_market_cap=current_mc,
            )

    if position.stop_loss_multiplier and position.stop_loss_multiplier > 0:
        sl_price = position.entry_price * (Decimal("1") - position.stop_loss_multiplier)
        if current_price <= sl_price:
            _logger.info(
                "Stop-Loss hit: position=%s token=%s current=%.10f sl=%.10f",
                position.id,
                position.token_address[:8],
                float(current_price),
                float(sl_price),
            )
            return CloseDecision(
                position_id=position.id,
                close_reason=CLOSE_REASON_STOP_LOSS,
                exit_price=current_price,
                exit_market_cap=current_mc,
            )

    if position.exit_market_cap_target and current_mc is not None:
        if current_mc >= position.exit_market_cap_target:
            _logger.info(
                "Exit MC hit: position=%s token=%s current_mc=%s target=%s",
                position.id,
                position.token_address[:8],
                current_mc,
                position.exit_market_cap_target,
            )
            return CloseDecision(
                position_id=position.id,
                close_reason=CLOSE_REASON_EXIT_MC,
                exit_price=current_price,
                exit_market_cap=current_mc,
            )

    return None
