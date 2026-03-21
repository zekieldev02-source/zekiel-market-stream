import logging
from decimal import Decimal

from app.schemas.market_data import MarketData

_logger = logging.getLogger(__name__)


class MarketDataCache:
    """In-memory cache of the latest market data per token (O(1) lookup).

    Stores the last MarketData snapshot received from Birdeye for each token.
    Thread-safety not required — asyncio is single-threaded.
    """

    def __init__(self) -> None:
        self._cache: dict[str, MarketData] = {}

    def update(
        self,
        token_address: str,
        price: Decimal,
        market_cap: Decimal | None,
    ) -> None:
        """Creates or updates the snapshot for a token."""
        from datetime import datetime, timezone

        self._cache[token_address] = MarketData(
            token_address=token_address,
            price=price,
            market_cap=market_cap,
            updated_at=datetime.now(tz=timezone.utc),
        )
        _logger.debug(
            "Cache updated: token=%s price=%s mc=%s",
            token_address[:8],
            price,
            market_cap,
        )

    def update_from(self, market_data: MarketData) -> None:
        self._cache[market_data.token_address] = market_data

    def get(self, token_address: str) -> MarketData | None:
        return self._cache.get(token_address)

    def bulk_get(self, addresses: set[str]) -> dict[str, MarketData]:
        """Returns available snapshots for the given tokens; missing ones are omitted."""
        return {addr: self._cache[addr] for addr in addresses if addr in self._cache}

    def get_all_tokens(self) -> set[str]:
        return set(self._cache.keys())

    def size(self) -> int:
        return len(self._cache)
