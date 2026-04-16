#!/usr/bin/env python3
"""Car Finder — Automated Used Car Search & Desktop Notification Script.

Scrapes multiple used car listing sites, deduplicates results,
and sends macOS desktop notifications + opens an HTML report.
"""
from __future__ import annotations

import sys
import os

# Ensure project root is on the path
sys.path.insert(0, os.path.dirname(__file__))

from config.logging_config import setup_logging
from config.settings import SearchCriteria, DB_PATH
from db.database import Database
from notifications.notifier import notify_listings

logger = setup_logging()


def get_scrapers():
    """Import and instantiate all available scrapers."""
    scrapers = []

    try:
        from scrapers.ksl_scraper import KSLScraper
        scrapers.append(KSLScraper())
    except ImportError as e:
        logger.warning("KSL scraper unavailable: %s", e)

    try:
        from scrapers.carscom_scraper import CarsComScraper
        scrapers.append(CarsComScraper())
    except ImportError as e:
        logger.warning("Cars.com scraper unavailable: %s", e)

    try:
        from scrapers.craigslist_scraper import CraigslistScraper
        scrapers.append(CraigslistScraper())
    except ImportError as e:
        logger.warning("Craigslist scraper unavailable: %s", e)

    try:
        from scrapers.cargurus_scraper import CarGurusScraper
        scrapers.append(CarGurusScraper())
    except ImportError as e:
        logger.warning("CarGurus scraper unavailable: %s", e)

    try:
        from scrapers.carvana_scraper import CarvanaScraper
        scrapers.append(CarvanaScraper())
    except ImportError as e:
        logger.warning("Carvana scraper unavailable: %s", e)

    try:
        from scrapers.carfax_scraper import CarfaxScraper
        scrapers.append(CarfaxScraper())
    except ImportError as e:
        logger.warning("Carfax scraper unavailable: %s", e)

    try:
        from scrapers.autotempest_scraper import AutoTempestScraper
        scrapers.append(AutoTempestScraper())
    except ImportError as e:
        logger.warning("AutoTempest scraper unavailable: %s", e)

    return scrapers


# Utah zip codes start with 840-847
UTAH_ZIPS = tuple(str(i) for i in range(840, 848))
UTAH_KEYWORDS = ("ut", "utah", "provo", "orem", "salt lake", "ogden", "lehi",
                 "draper", "sandy", "west jordan", "west valley", "murray",
                 "layton", "bountiful", "riverton", "herriman", "american fork",
                 "pleasant grove", "spanish fork", "springville", "payson",
                 "lindon", "saratoga", "eagle mountain", "cedar", "st george",
                 "logan", "midvale", "taylorsville", "cottonwood", "clearfield",
                 "roy", "tooele", "park city", "heber")


def _is_in_utah(listing) -> bool:
    """Check if a listing is located in Utah."""
    loc = (listing.location or "").lower().strip()
    # No location info — let it through (benefit of the doubt for local scrapers like KSL)
    if not loc:
        return listing.source in ("ksl", "craigslist")
    # Check for Utah indicators
    if ", ut" in loc or "utah" in loc:
        return True
    if any(loc.startswith(z) for z in UTAH_ZIPS):
        return True
    if any(city in loc for city in UTAH_KEYWORDS):
        return True
    return False


def run():
    logger.info("=" * 50)
    logger.info("Car Finder starting")

    criteria = SearchCriteria()
    db = Database(DB_PATH)

    # Phase 1: Scrape all sources
    all_listings = []
    scrapers = get_scrapers()

    if not scrapers:
        logger.error("No scrapers available — exiting")
        return

    for scraper in scrapers:
        try:
            logger.info("Running %s scraper...", scraper.name)
            listings = scraper.search(criteria)
            logger.info("%s: found %d listings", scraper.name, len(listings))
            all_listings.extend(listings)
        except Exception as e:
            logger.error("%s scraper failed: %s", scraper.name, e, exc_info=True)

    logger.info("Total scraped: %d listings from %d sources", len(all_listings), len(scrapers))

    if not all_listings:
        logger.warning(
            "Zero listings found across ALL scrapers — "
            "this may indicate all scrapers are broken"
        )
        return

    # Phase 2: Filter, dedup, and store
    all_listings = [
        l for l in all_listings
        if l.price and 0 < l.price <= criteria.max_price
        and (l.mileage is None or l.mileage <= criteria.max_mileage)
        and _is_in_utah(l)
    ]
    logger.info("After filters ($%d max, Utah only): %d listings", criteria.max_price, len(all_listings))

    new_listings = db.insert_listings(all_listings)
    logger.info("New unique listings: %d", len(new_listings))

    # Phase 3: Get unsent listings and notify
    unsent = db.get_unsent_listings()
    logger.info("Unsent listings to notify: %d", len(unsent))

    if not unsent:
        logger.info("No new listings to notify about")
        return

    notified = notify_listings(unsent)

    # Mark notified listings as sent
    sent_ids = [l.id for l in notified if l.id is not None]
    if sent_ids:
        db.mark_as_sent(sent_ids)

    logger.info(
        "Run complete: %d scraped, %d new, %d notified",
        len(all_listings), len(new_listings), len(sent_ids),
    )


if __name__ == "__main__":
    try:
        run()
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    except Exception as e:
        logger.critical("Fatal error: %s", e, exc_info=True)
        sys.exit(1)
