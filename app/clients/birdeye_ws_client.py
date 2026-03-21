import asyncio
import json
import logging
from collections.abc import Callable, Coroutine
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

import websockets
import websockets.exceptions

from app.core.config import settings
from app.schemas.market_data import MarketData

_logger = logging.getLogger(__name__)

type OnMarketDataCallback = Callable[[MarketData], Coroutine[Any, Any, None]]

# Birdeye WebSocket message types
_TYPE_SUBSCRIBE = "SUBSCRIBE_PRICE"
_TYPE_UNSUBSCRIBE = "UNSUBSCRIBE_PRICE"
_TYPE_PRICE_DATA = "PRICE_DATA"


class BirdeyeWsClient:
    """WebSocket client for Birdeye real-time token price tracking.

    Protocol: Birdeye WebSocket API (public-api.birdeye.so/socket/solana).
    Messages: SUBSCRIBE_PRICE / UNSUBSCRIBE_PRICE per token, PRICE_DATA updates.

    market_cap is extracted from the "marketCap" field if present, None otherwise —
    exit_mc_hit will only trigger when Birdeye includes it in the message.

    To swap for a REST polling client or another source, replace this class
    without touching call sites (subscribe_tokens, unsubscribe_tokens, listen_forever).
    """

    def __init__(self) -> None:
        self._ws: websockets.WebSocketClientProtocol | None = None

    def is_connected(self) -> bool:
        return self._ws is not None and not self._ws.closed

    async def connect(self) -> None:
        """Opens the WebSocket connection to Birdeye."""
        url = settings.birdeye_ws_endpoint
        _logger.info("Connecting to Birdeye WebSocket: %s", url.split("?")[0])
        self._ws = await websockets.connect(
            url,
            ping_interval=20,
            ping_timeout=10,
            close_timeout=5,
        )
        _logger.info("Birdeye WebSocket connected.")

    async def subscribe_tokens(self, addresses: set[str]) -> None:
        """Sends one SUBSCRIBE_PRICE message per token address."""
        if not addresses or self._ws is None:
            return

        for address in addresses:
            payload = {
                "type": _TYPE_SUBSCRIBE,
                "data": {"queryType": "simple", "queryValue": address},
            }
            await self._ws.send(json.dumps(payload))
            _logger.debug("Birdeye subscribe: %s", address[:8])

        _logger.info("Birdeye subscription sent for %d token(s).", len(addresses))

    async def unsubscribe_tokens(self, addresses: set[str]) -> None:
        """Sends one UNSUBSCRIBE_PRICE message per token address."""
        if not addresses or self._ws is None:
            return

        for address in addresses:
            payload = {
                "type": _TYPE_UNSUBSCRIBE,
                "data": {"queryType": "simple", "queryValue": address},
            }
            try:
                await self._ws.send(json.dumps(payload))
                _logger.debug("Birdeye unsubscribe: %s", address[:8])
            except websockets.exceptions.WebSocketException:
                pass

        _logger.info("Birdeye unsubscribe sent for %d token(s).", len(addresses))

    async def listen_forever(self, on_market_data: OnMarketDataCallback) -> None:
        """Listens for Birdeye PRICE_DATA messages and dispatches them to the callback.

        Raises websockets.exceptions.ConnectionClosed on disconnect so the worker can reconnect.
        """
        if self._ws is None:
            raise RuntimeError("WebSocket not connected. Call connect() first.")

        async for raw in self._ws:
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                _logger.warning("Non-JSON message from Birdeye ignored.")
                continue

            if msg.get("type") != _TYPE_PRICE_DATA:
                continue

            market_data = _parse_price_update(msg)
            if market_data is None:
                continue

            try:
                await on_market_data(market_data)
            except Exception:
                _logger.exception("Error in on_market_data callback.")

    async def close(self) -> None:
        """Closes the WebSocket connection cleanly."""
        if self._ws is not None:
            await self._ws.close()
            self._ws = None
            _logger.info("Birdeye connection closed.")


def _parse_price_update(msg: dict) -> MarketData | None:
    """Parses a Birdeye PRICE_DATA message into a normalized MarketData.

    Returns None if required fields (price, token_address) are missing.
    """
    try:
        data = msg.get("data", {})
        token_address: str = data.get("queryValue", "")
        raw_price = data.get("value")

        if not token_address or raw_price is None:
            return None

        price = Decimal(str(raw_price))

        raw_mc = data.get("marketCap") or data.get("market_cap")
        market_cap: Decimal | None = None
        if raw_mc is not None:
            try:
                market_cap = Decimal(str(raw_mc))
            except (InvalidOperation, TypeError):
                pass

        unix_time = data.get("updateUnixTime")
        if unix_time:
            updated_at = datetime.fromtimestamp(unix_time, tz=timezone.utc)
        else:
            updated_at = datetime.now(tz=timezone.utc)

        return MarketData(
            token_address=token_address,
            price=price,
            market_cap=market_cap,
            updated_at=updated_at,
        )

    except (InvalidOperation, TypeError, ValueError) as exc:
        _logger.debug("Failed to parse Birdeye message: %s", exc)
        return None


async def wait_with_reconnect_log(seconds: int) -> None:
    _logger.info("Reconnecting to Birdeye in %ds...", seconds)
    await asyncio.sleep(seconds)
