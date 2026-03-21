import asyncio

from app.core.logging import setup_logging
from app.workers.market_stream_worker import MarketStreamWorker


async def main() -> None:
    setup_logging()
    worker = MarketStreamWorker()
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
