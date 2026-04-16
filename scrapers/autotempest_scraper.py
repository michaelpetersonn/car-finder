from __future__ import annotations

import re
import json
import logging
from typing import Optional

from config.settings import SearchCriteria
from db.models import Listing
from scrapers.utils import url_to_id, parse_price, parse_mileage, polite_delay

logger = logging.getLogger("car_finder.scrapers.autotempest")


class AutoTempestScraper:
    """Scrapes AutoTempest using Playwright (headless browser).

    AutoTempest is a meta-search engine that aggregates listings from
    AutoTrader, eBay Motors, and other sources. This effectively covers
    sites that are difficult to scrape individually.
    """

    BASE_URL = "https://www.autotempest.com/results"

    @property
    def name(self) -> str:
        return "autotempest"

    def search(self, criteria: SearchCriteria) -> list[Listing]:
        all_listings = []

        for make in criteria.makes:
            logger.info("Searching AutoTempest for %s", make)
            try:
                listings = self._search_make(criteria, make)
                all_listings.extend(listings)
            except Exception as e:
                logger.error("AutoTempest search failed for %s: %s", make, e)

            if len(criteria.makes) > 1:
                polite_delay(5, 10)

        logger.info("AutoTempest total: %d listings", len(all_listings))
        return all_listings

    def _search_make(self, criteria: SearchCriteria, make: str) -> list[Listing]:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            logger.error("Playwright not installed. Run: pip install playwright && playwright install chromium")
            return []

        params = {
            "make": make,
            "zip": criteria.zip_code,
            "radius": str(criteria.radius_miles),
            "maxprice": str(criteria.max_price),
            "maxmiles": str(criteria.max_mileage),
        }
        query_string = "&".join(f"{k}={v}" for k, v in params.items())
        url = f"{self.BASE_URL}?{query_string}"

        listings = []

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
                viewport={"width": 1920, "height": 1080},
            )
            page = context.new_page()

            try:
                page.goto(url, wait_until="networkidle", timeout=60000)
                page.wait_for_timeout(5000)

                # Try to find listing elements
                cards = page.query_selector_all(".result-item, .listing-item, [class*=result]")
                logger.info("AutoTempest found %d result elements", len(cards))

                for card in cards:
                    try:
                        listing = self._parse_card(card, make)
                        if listing:
                            listings.append(listing)
                    except Exception as e:
                        logger.warning("Failed to parse AutoTempest card: %s", e)
                        continue

            except Exception as e:
                logger.error("AutoTempest page load failed: %s", e)
            finally:
                browser.close()

        return listings

    # Section headers and non-vehicle text to skip
    SKIP_TITLES = {
        "compare other sites", "no results found", "no sources selected",
        "check for results", "facebook marketplace", "results beyond",
        "other results", "ebay results", "cars.com results",
        "cargurus results", "autotrader results",
    }

    def _parse_card(self, card, make: str) -> Optional[Listing]:
        title_el = card.query_selector("h2, .title, .listing-title, a")
        title = title_el.inner_text().strip() if title_el else ""
        if not title:
            return None

        # Skip section headers and non-vehicle elements
        title_lower = title.lower().strip()
        for skip in self.SKIP_TITLES:
            if skip in title_lower:
                return None
        # Skip if title looks like a region header (e.g., "Provo / Orem, UT")
        if "/" in title and not re.search(r'\b(19|20)\d{2}\b', title):
            return None

        price_el = card.query_selector(".price, [class*=price]")
        price_text = price_el.inner_text().strip() if price_el else ""
        price = parse_price(price_text)

        # Skip entries with no price — likely not real listings
        if not price or price <= 0:
            return None

        mileage_el = card.query_selector(".mileage, [class*=mile]")
        mileage_text = mileage_el.inner_text().strip() if mileage_el else ""
        mileage = parse_mileage(mileage_text)

        link_el = card.query_selector("a[href]")
        url = link_el.get_attribute("href") if link_el else ""
        if url and not url.startswith("http"):
            url = f"https://www.autotempest.com{url}"

        # Skip entries with no valid URL
        if not url or "autotempest.com/external-source" in url:
            return None

        # Determine source from the card
        source_el = card.query_selector(".source, [class*=source]")
        source_name = source_el.inner_text().strip() if source_el else "autotempest"

        location_el = card.query_selector(".location, [class*=location]")
        location = location_el.inner_text().strip() if location_el else ""

        year_match = re.search(r'\b(19|20)\d{2}\b', title)
        year = int(year_match.group()) if year_match else None

        img_el = card.query_selector("img")
        image_url = img_el.get_attribute("src") if img_el else None

        external_id = url_to_id(url) if url else url_to_id(title)

        return Listing(
            source=f"autotempest:{source_name}",
            external_id=external_id,
            title=title,
            price=price or 0,
            mileage=mileage,
            year=year,
            make=make.capitalize(),
            model="",
            location=location,
            url=url,
            image_url=image_url,
        )
