import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

import httpx

from app.core.config import settings
from app.schemas.close_position import CloseDecision
from app.schemas.open_position import OpenPosition

_logger = logging.getLogger(__name__)

_HEADERS = {
    "X-Internal-API-Key": settings.INTERNAL_API_KEY,
    "Content-Type": "application/json",
}


async def get_open_positions() -> list[OpenPosition] | None:
    """Fetches open paper positions from the backend.

    Returns a list (may be empty) or None if the backend is unavailable.
    401 is logged; 5xx returns None.
    """
    url = f"{settings.BACKEND_URL}/internal/positions/open"
    try:
        async with httpx.AsyncClient(timeout=settings.HTTP_TIMEOUT_SECONDS) as client:
            resp = await client.get(url, headers=_HEADERS)

            if resp.status_code == 401:
                _logger.warning("Backend: 401 Unauthorized — check INTERNAL_API_KEY.")
                return None

            resp.raise_for_status()
            data = resp.json().get("data", {})
            positions_raw: list[dict] = data.get("positions", [])
            return [_parse_position(p) for p in positions_raw if _parse_position(p) is not None]

    except httpx.HTTPStatusError as exc:
        _logger.warning("Backend get_open_positions HTTP error: %s", exc.response.status_code)
        return None
    except httpx.RequestError as exc:
        _logger.warning("Backend get_open_positions request error: %s", exc)
        return None


async def close_position(decision: CloseDecision) -> bool:
    """Sends a close decision to the backend.

    Returns True on 200. 409 (already closed) is silently ignored.
    404 and 401 are logged. Returns False in all other cases.
    """
    url = f"{settings.BACKEND_URL}/paper-trading/positions/{decision.position_id}/close"
    try:
        async with httpx.AsyncClient(timeout=settings.HTTP_TIMEOUT_SECONDS) as client:
            resp = await client.patch(url, headers=_HEADERS, json=decision.to_payload())

            if resp.status_code == 200:
                _logger.info(
                    "Position closed: id=%s reason=%s price=%s",
                    decision.position_id,
                    decision.close_reason,
                    decision.exit_price,
                )
                return True

            if resp.status_code == 409:
                _logger.debug(
                    "Position already closed (ignored): id=%s", decision.position_id
                )
                return False

            if resp.status_code == 404:
                _logger.warning(
                    "Position not found on backend: id=%s", decision.position_id
                )
                return False

            if resp.status_code == 401:
                _logger.warning("Backend close_position: 401 Unauthorized.")
                return False

            _logger.warning(
                "Backend close_position: unexpected %s for id=%s",
                resp.status_code,
                decision.position_id,
            )
            return False

    except httpx.RequestError as exc:
        _logger.warning(
            "Backend close_position request error pour id=%s: %s",
            decision.position_id,
            exc,
        )
        return False


def _parse_position(raw: dict) -> OpenPosition | None:
    """Converts a raw API dict into a typed OpenPosition. Returns None if required fields are missing."""
    try:
        return OpenPosition(
            id=uuid.UUID(str(raw["id"])),
            user_id=uuid.UUID(str(raw["user_id"])),
            token_address=str(raw["token_address"]),
            token_symbol=raw.get("token_symbol"),
            entry_price=Decimal(str(raw["entry_price"])),
            amount=Decimal(str(raw["amount"])),
            quantity=_to_decimal_or_none(raw.get("quantity")),
            take_profit_multiplier=_to_decimal_or_none(raw.get("take_profit_multiplier")),
            stop_loss_multiplier=_to_decimal_or_none(raw.get("stop_loss_multiplier")),
            entry_market_cap=_to_decimal_or_none(raw.get("entry_market_cap")),
            exit_market_cap_target=_to_decimal_or_none(raw.get("exit_market_cap_target")),
            opened_at=datetime.fromisoformat(str(raw["opened_at"])).replace(
                tzinfo=timezone.utc
            ),
            status=str(raw.get("status", "OPEN")),
        )
    except (KeyError, ValueError, InvalidOperation) as exc:
        _logger.debug("Failed to parse position %s: %s", raw.get("id"), exc)
        return None


def _to_decimal_or_none(value) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError):
        return None
