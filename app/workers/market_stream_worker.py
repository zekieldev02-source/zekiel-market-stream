import asyncio
import logging

from app.clients import backend_client
from app.clients import dexscreener_client
from app.core.config import settings
from app.schemas.open_position import OpenPosition
from app.services.position_monitor_service import PositionMonitorService

_logger = logging.getLogger(__name__)


class MarketStreamWorker:
    """Orchestrates two concurrent loops.

    refresh_loop: fetches open positions from the backend every OPEN_POSITIONS_REFRESH_SECONDS.

    poll_loop: fetches prices from DexScreener for all tracked tokens every POLL_INTERVAL_SECONDS,
        then evaluates each position for TP/exit MC and triggers automatic closes.
    """

    def __init__(self) -> None:
        self._open_positions: list[OpenPosition] = []
        self._position_monitor = PositionMonitorService()

    async def run(self) -> None:
        _logger.info("MarketStreamWorker started.")
        await asyncio.gather(
            self._refresh_loop(),
            self._poll_loop(),
        )

    async def _refresh_loop(self) -> None:
        while True:
            try:
                positions = await backend_client.get_open_positions()
                if positions is not None:
                    self._open_positions = positions
                    _logger.debug(
                        "Refresh: %d open position(s) tracked.", len(self._open_positions)
                    )
            except Exception:
                _logger.exception("Error in refresh_loop (continued).")

            await asyncio.sleep(settings.OPEN_POSITIONS_REFRESH_SECONDS)

    async def _poll_loop(self) -> None:
        while True:
            try:
                if self._open_positions:
                    token_addresses = [p.token_address for p in self._open_positions]
                    market_data = await dexscreener_client.get_multiple_tokens_market_data(
                        token_addresses
                    )
                    await self._position_monitor.run_cycle(self._open_positions, market_data)
            except Exception:
                _logger.exception("Error in poll_loop (continued).")

            await asyncio.sleep(settings.POLL_INTERVAL_SECONDS)
