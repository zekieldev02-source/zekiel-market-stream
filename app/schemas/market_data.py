from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True)
class MarketData:
    """Market snapshot for a token at a given point in time.

    market_cap is optional — provided by DexScreener when available (marketCap or fdv).
    When None, exit_mc_hit evaluation is skipped for that token.
    """

    token_address: str
    price: Decimal
    market_cap: Decimal | None
    updated_at: datetime
