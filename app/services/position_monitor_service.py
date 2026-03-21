import logging

from app.clients import backend_client
from app.schemas.close_position import CloseDecision
from app.schemas.open_position import OpenPosition
from app.services import evaluation_service
from app.services.market_data_cache_service import MarketDataCache

_logger = logging.getLogger(__name__)


class PositionMonitorService:
    """Evaluates open positions and executes closures each cycle.

    Phase 1 (read-only): evaluates all positions against cached market data,
    collecting CloseDecisions without calling the backend.
    Phase 2 (write): sends each decision to the backend independently —
    one failure does not block the others.
    """

    async def run_cycle(
        self,
        positions: list[OpenPosition],
        cache: MarketDataCache,
    ) -> None:
        """Runs a full evaluate + close cycle. No-op if positions list is empty."""
        if not positions:
            return

        decisions = self._evaluate_all(positions, cache)

        if not decisions:
            return

        _logger.info(
            "%d position(s) to close this cycle.", len(decisions)
        )
        await self._close_all(decisions)

    def _evaluate_all(
        self,
        positions: list[OpenPosition],
        cache: MarketDataCache,
    ) -> list[CloseDecision]:
        """Phase 1: evaluates all positions against the cache, returns close decisions."""
        decisions: list[CloseDecision] = []

        for position in positions:
            market_data = cache.get(position.token_address)
            if market_data is None:
                continue

            try:
                decision = evaluation_service.evaluate(position, market_data)
                if decision is not None:
                    decisions.append(decision)
            except Exception:
                _logger.exception(
                    "Error evaluating position %s (skipped).",
                    position.id,
                )

        return decisions

    async def _close_all(self, decisions: list[CloseDecision]) -> None:
        """Phase 2: sends each close decision to the backend independently."""
        for decision in decisions:
            try:
                success = await backend_client.close_position(decision)
                if not success:
                    _logger.debug(
                        "Close ignored or failed for position=%s reason=%s",
                        decision.position_id,
                        decision.close_reason,
                    )
            except Exception:
                _logger.exception(
                    "Unexpected error closing position %s (skipped).",
                    decision.position_id,
                )
