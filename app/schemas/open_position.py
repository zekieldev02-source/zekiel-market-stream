import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True)
class OpenPosition:
    """Open paper position received from the backend.

    Contains all data needed to evaluate exit conditions:
    entry_price * take_profit_multiplier → TP threshold
    exit_market_cap_target              → exit MC threshold
    """

    id: uuid.UUID
    user_id: uuid.UUID
    token_address: str
    token_symbol: str | None
    entry_price: Decimal
    amount: Decimal
    quantity: Decimal | None
    take_profit_multiplier: Decimal | None
    stop_loss_multiplier: Decimal | None
    entry_market_cap: Decimal | None
    exit_market_cap_target: Decimal | None
    opened_at: datetime
    status: str
