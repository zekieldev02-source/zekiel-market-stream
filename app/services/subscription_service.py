import logging

from app.clients.birdeye_ws_client import BirdeyeWsClient

_logger = logging.getLogger(__name__)


class SubscriptionService:
    """Syncs Birdeye subscriptions with the tokens of open positions.

    Delta strategy: subscribes only to new tokens, unsubscribes stale ones.
    No-op if the token set hasn't changed. Birdeye supports per-token subscribe/unsubscribe
    so no global resubscribe is needed.
    """

    def __init__(self) -> None:
        self._subscribed: set[str] = set()

    async def sync(
        self,
        desired_tokens: set[str],
        birdeye_client: BirdeyeWsClient,
    ) -> None:
        """Syncs Birdeye subscriptions to the desired token set. No-op if unchanged."""
        if desired_tokens == self._subscribed:
            return

        to_add = desired_tokens - self._subscribed
        to_remove = self._subscribed - desired_tokens

        if to_remove:
            _logger.info("Unsubscribing from %d token(s).", len(to_remove))
            await birdeye_client.unsubscribe_tokens(to_remove)
            self._subscribed -= to_remove

        if to_add:
            _logger.info(
                "Subscribing to %d new token(s). Total tracked: %d.",
                len(to_add),
                len(desired_tokens),
            )
            await birdeye_client.subscribe_tokens(to_add)
            self._subscribed |= to_add

    def get_subscribed(self) -> set[str]:
        return set(self._subscribed)

    def clear(self) -> None:
        """Resets local state — called on WebSocket reconnect."""
        self._subscribed = set()
