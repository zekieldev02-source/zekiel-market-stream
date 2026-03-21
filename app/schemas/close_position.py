import uuid
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class CloseDecision:
    """Close decision emitted by evaluation_service when an exit condition is met.

    Consumed by position_monitor_service and backend_client to call
    PATCH /paper-trading/positions/{position_id}/close.
    """

    position_id: uuid.UUID
    close_reason: str
    exit_price: Decimal
    exit_market_cap: Decimal | None

    def to_payload(self) -> dict:
        payload: dict = {
            "exit_price": str(self.exit_price),
            "close_reason": self.close_reason,
        }
        if self.exit_market_cap is not None:
            payload["exit_market_cap"] = str(self.exit_market_cap)
        return payload
