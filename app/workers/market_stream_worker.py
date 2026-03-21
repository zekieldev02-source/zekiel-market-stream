import asyncio
import logging

import websockets.exceptions

from app.clients import backend_client
from app.clients.birdeye_ws_client import BirdeyeWsClient, wait_with_reconnect_log
from app.core.config import settings
from app.schemas.market_data import MarketData
from app.schemas.open_position import OpenPosition
from app.services.market_data_cache_service import MarketDataCache
from app.services.position_monitor_service import PositionMonitorService
from app.services.subscription_service import SubscriptionService

_logger = logging.getLogger(__name__)


class MarketStreamWorker:
    """Orchestrates three concurrent loops.

    refresh_loop: periodically fetches open positions from the backend and
        syncs Birdeye subscriptions when the token set changes.

    monitor_loop: periodically evaluates open positions against cached market data
        and triggers automatic closes (TP, exit MC) via the backend.

    listen_loop: maintains the Birdeye WebSocket with auto-reconnect and
        updates the cache on every price message.
    """

    def __init__(self) -> None:
        self._cache = MarketDataCache()
        self._subscription_service = SubscriptionService()
        self._birdeye_client = BirdeyeWsClient()
        self._position_monitor = PositionMonitorService()
        self._open_positions: list[OpenPosition] = []

    async def run(self) -> None:
        _logger.info("MarketStreamWorker started.")
        await asyncio.gather(
            self._refresh_loop(),
            self._monitor_loop(),
            self._listen_loop(),
        )

    async def _refresh_loop(self) -> None:
        while True:
            try:
                positions = await backend_client.get_open_positions()
                if positions is not None:
                    self._open_positions = positions
                    tokens = {p.token_address for p in positions}

                    if self._birdeye_client.is_connected():
                        await self._subscription_service.sync(
                            tokens, self._birdeye_client
                        )

                    _logger.debug(
                        "Refresh: %d open position(s), %d token(s) tracked.",
                        len(self._open_positions),
                        len(tokens),
                    )
            except Exception:
                _logger.exception("Error in refresh_loop (continued).")

            await asyncio.sleep(settings.OPEN_POSITIONS_REFRESH_SECONDS)

    async def _monitor_loop(self) -> None:
        while True:
            try:
                await self._position_monitor.run_cycle(
                    self._open_positions, self._cache
                )
            except Exception:
                _logger.exception("Error in monitor_loop (continued).")

            await asyncio.sleep(settings.MONITOR_INTERVAL_SECONDS)

    async def _listen_loop(self) -> None:
        """Birdeye WebSocket loop with automatic reconnect."""
        while True:
            try:
                await self._birdeye_client.connect()

                self._subscription_service.clear()
                tokens = {p.token_address for p in self._open_positions}
                await self._subscription_service.sync(tokens, self._birdeye_client)

                await self._birdeye_client.listen_forever(self._on_market_data)

            except websockets.exceptions.ConnectionClosed as exc:
                _logger.warning("Birdeye connection closed: %s.", exc)
            except OSError as exc:
                _logger.warning("Birdeye network error: %s.", exc)
            except Exception:
                _logger.exception("Unexpected error in listen_loop.")
            finally:
                await self._birdeye_client.close()

            await wait_with_reconnect_log(settings.WS_RECONNECT_SECONDS)

    async def _on_market_data(self, market_data: MarketData) -> None:
        self._cache.update_from(market_data)
