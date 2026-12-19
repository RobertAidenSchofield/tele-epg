import asyncio
import logging
import sys

from app.config import load_settings
from app.espn import ESPNEnricher
from app.output import GistPublisher
from app.pipeline import run_epg_cycle
from app.telegram import EPGTelegramClient

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger(__name__)


async def main() -> None:
    """Main execution loop."""
    settings = load_settings()
    if not settings.validate():
        logger.error("Missing one or more required environment variables. Please check your configuration.")
        sys.exit(1)

    client = EPGTelegramClient(settings)
    enricher = ESPNEnricher()
    publisher = GistPublisher(settings.github_token, settings.gist_id)

    try:
        await client.start()
        while True:
            try:
                await run_epg_cycle(
                    client,
                    enricher,
                    settings.epg_output_file,
                    publisher,
                )
            except KeyboardInterrupt:
                logger.info("Shutdown requested. Exiting.")
                break
            except Exception as e:
                logger.error("An unexpected error occurred in the main loop: %s", e, exc_info=True)

            logger.info("Sleeping for %s hours...", settings.update_interval_hours)
            await asyncio.sleep(settings.update_interval_hours * 3600)
    finally:
        logger.info("Shutting down Telegram client...")
        await client.stop()


if __name__ == "__main__":
    asyncio.run(main())
