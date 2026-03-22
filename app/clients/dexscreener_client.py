"""DexScreener client for real-time price polling.

Replaces the Birdeye WebSocket. Fetches price and market_cap for all tracked
tokens in a single batch request every POLL_INTERVAL_SECONDS.
No API key required (public API). Max 30 addresses per call.
"""

import logging
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

import httpx

from app.schemas.market_data import MarketData

_logger = logging.getLogger(__name__)

_BASE_URL = "https://api.dexscreener.com"
_TIMEOUT = 5.0
_MAX_PER_BATCH = 30


async def get_multiple_tokens_market_data(
    token_addresses: list[str],
) -> dict[str, MarketData]:
    """Fetches price and market_cap for a list of token addresses.

    Returns a dict keyed by token_address. Tokens not found or that error are absent.
    Splits into batches of 30 automatically.
    """
    if not token_addresses:
        return {}

    result: dict[str, MarketData] = {}
    unique = list(dict.fromkeys(token_addresses))
    batches = [unique[i: i + _MAX_PER_BATCH] for i in range(0, len(unique), _MAX_PER_BATCH)]

    async with httpx.AsyncClient(
        base_url=_BASE_URL,
        timeout=_TIMEOUT,
        headers={"User-Agent": "ZekielMarketStream/1.0"},
    ) as client:
        for batch in batches:
            batch_result = await _fetch_batch(client, batch)
            result.update(batch_result)

    return result


async def _fetch_batch(
    client: httpx.AsyncClient,
    addresses: list[str],
) -> dict[str, MarketData]:
    result: dict[str, MarketData] = {}
    try:
        resp = await client.get(f"/latest/dex/tokens/{','.join(addresses)}")
        resp.raise_for_status()
        pairs: list[dict] = resp.json().get("pairs") or []
    except httpx.RequestError as exc:
        _logger.warning("DexScreener: network error — %s", exc)
        return result
    except httpx.HTTPStatusError as exc:
        _logger.warning("DexScreener: HTTP %s", exc.response.status_code)
        return result
    except (ValueError, KeyError) as exc:
        _logger.warning("DexScreener: invalid response — %s", exc)
        return result

    # Normalize addresses to lowercase for case-insensitive matching
    addr_map = {a.lower(): a for a in addresses}

    pairs_by_token: dict[str, list[dict]] = {}
    for pair in pairs:
        if pair.get("chainId") != "solana":
            continue
        addr_raw: str = (pair.get("baseToken") or {}).get("address", "").lower()
        original_addr = addr_map.get(addr_raw)
        if original_addr:
            pairs_by_token.setdefault(original_addr, []).append(pair)

    now = datetime.now(tz=timezone.utc)
    for token_address, token_pairs in pairs_by_token.items():
        market_data = _best_pair_to_market_data(token_address, token_pairs, now)
        if market_data is not None:
            result[token_address] = market_data

    return result


def _best_pair_to_market_data(
    token_address: str,
    pairs: list[dict],
    now: datetime,
) -> MarketData | None:
    sorted_pairs = sorted(
        pairs,
        key=lambda p: float((p.get("liquidity") or {}).get("usd") or 0),
        reverse=True,
    )

    for pair in sorted_pairs:
        price_str = pair.get("priceNative")
        if not price_str:
            continue
        try:
            price = Decimal(str(price_str))
        except InvalidOperation:
            continue

        mc_raw = pair.get("marketCap") or pair.get("fdv")
        market_cap: Decimal | None = None
        if mc_raw is not None:
            try:
                market_cap = Decimal(str(mc_raw))
            except InvalidOperation:
                pass

        return MarketData(
            token_address=token_address,
            price=price,
            market_cap=market_cap,
            updated_at=now,
        )

    return None
