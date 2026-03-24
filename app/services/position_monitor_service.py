import logging

from app.clients import backend_client
from app.schemas.close_position import CloseDecision
from app.schemas.market_data import MarketData
from app.schemas.open_position import OpenPosition
from app.services import evaluation_service

_logger = logging.getLogger(__name__)


class PositionMonitorService:
    """Evaluates open positions and executes closures each cycle.

    Phase 1 (read-only): evaluates all positions against fresh market data.
    Phase 2 (write): sends each close decision to the backend independently.
    """

    async def run_cycle(
        self,
        positions: list[OpenPosition],
        market_data: dict[str, MarketData],
    ) -> None:
        if not positions:
            return

        decisions = self._evaluate_all(positions, market_data)

        if not decisions:
            return

        _logger.info("%d position(s) to close this cycle.", len(decisions))
        await self._close_all(decisions)

    def _evaluate_all(
        self,
        positions: list[OpenPosition],
        market_data: dict[str, MarketData],
    ) -> list[CloseDecision]:
        decisions: list[CloseDecision] = []

        for position in positions:
            data = market_data.get(position.token_address)
            if data is None:
                continue

            try:
                decision = evaluation_service.evaluate(position, data)
                if decision is not None:
                    decisions.append(decision)
            except Exception:
                _logger.exception("Error evaluating position %s (skipped).", position.id)

        return decisions

    async def _close_all(self, decisions: list[CloseDecision]) -> None:
        for decision in decisions:
            try:
                success = await backend_client.close_position(decision)
                if not success:
                    _logger.warning(
                        "Close ignored for position=%s reason=%s",
                        decision.position_id,
                        decision.close_reason,
                    )
            except Exception:
                _logger.exception("Unexpected error closing position %s (skipped).", decision.position_id)
