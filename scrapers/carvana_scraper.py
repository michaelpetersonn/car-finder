from __future__ import annotations

import re
import json
import logging
from typing import Optional

from config.settings import SearchCriteria
from db.models import Listing
from scrapers.utils import url_to_id, polite_delay

logger = logging.getLogger("car_finder.scrapers.carvana")


class CarvanaScraper:
    """Scrapes Carvana using Playwright.

    Carvana is a fully client-rendered SPA with PerimeterX bot protection.
    We use Playwright to render the page and extract listing data from
    the DOM or JSON-LD structured data.
    """

    @property
    def name(self) -> str:
        return "carvana"

    def search(self, criteria: SearchCriteria) -> list[Listing]:
        all_listings = []

        for make in criteria.makes:
            logger.info("Searching Carvana for %s", make)
            try:
                listings = self._search_make(criteria, make)
                all_listings.extend(listings)
            except Exception as e:
                logger.error("Carvana search failed for %s: %s", make, e)

            if len(criteria.makes) > 1:
                polite_delay(8, 15)

        logger.info("Carvana total: %d listings", len(all_listings))
        return all_listings

    def _search_make(self, criteria: SearchCriteria, make: str) -> list[Listing]:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            logger.error("Playwright not installed")
            return []

        url = (
            f"https://www.carvana.com/cars/{make.lower()}"
            f"?price-to={criteria.max_price}"
            f"&mileage-to={criteria.max_mileage}"
        )

        listings = []

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
                viewport={"width": 1920, "height": 1080},
            )
            page = context.new_page()

            try:
                page.goto(url, wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(8000)

                # Try to extract JSON-LD vehicle data
                ld_scripts = page.query_selector_all('script[type="application/ld+json"]')
                for script in ld_scripts:
                    try:
                        content = script.inner_text()
                        data = json.loads(content)
                        if isinstance(data, dict) and data.get("@type") == "Vehicle":
                            listing = self._parse_jsonld(data, make)
                            if listing:
                                listings.append(listing)
                        elif isinstance(data, list):
                            for item in data:
                                if isinstance(item, dict) and item.get("@type") == "Vehicle":
                                    listing = self._parse_jsonld(item, make)
                                    if listing:
                                        listings.append(listing)
                    except json.JSONDecodeError:
                        continue

                # If no JSON-LD, try DOM scraping
                if not listings:
                    cards = page.query_selector_all('[data-testid*="vehicle"], [class*="vehicle-card"], article')
                    logger.info("Carvana DOM cards found: %d", len(cards))

                    for card in cards:
                        try:
                            listing = self._parse_dom_card(card, make)
                            if listing:
                                listings.append(listing)
                        except Exception as e:
                            logger.warning("Failed to parse Carvana card: %s", e)

            except Exception as e:
                logger.error("Carvana page load failed: %s", e)
            finally:
                browser.close()

        return listings

    def _parse_jsonld(self, data: dict, make: str) -> Optional[Listing]:
        name = data.get("name", "")
        sku = str(data.get("sku", ""))
        price_str = str(data.get("offers", {}).get("price", "0"))
        price = int(float(price_str)) if price_str else 0
        mileage = data.get("mileageFromOdometer")
        if isinstance(mileage, dict):
            mileage = mileage.get("value")
        mileage = int(mileage) if mileage else None
        description = data.get("description", "")
        image = data.get("image", "")

        year_match = re.search(r'\b(19|20)\d{2}\b', name)
        year = int(year_match.group()) if year_match else None

        url = data.get("url", f"https://www.carvana.com/vehicle/{sku}")
        if not url.startswith("http"):
            url = f"https://www.carvana.com{url}"

        external_id = sku or url_to_id(url)

        return Listing(
            source="carvana",
            external_id=external_id,
            title=name,
            price=price,
            mileage=mileage,
            year=year,
            make=make.capitalize(),
            model="",
            location="",
            url=url,
            image_url=image if isinstance(image, str) else "",
        )

    def _parse_dom_card(self, card, make: str) -> Optional[Listing]:
        title_el = card.query_selector("h2, [class*=title], [class*=name]")
        title = title_el.inner_text().strip() if title_el else ""
        if not title:
            return None

        price_el = card.query_selector("[class*=price]")
        price_text = price_el.inner_text().strip() if price_el else "0"
        price = int(re.sub(r'[^\d]', '', price_text) or 0)

        mileage_el = card.query_selector("[class*=mile]")
        mileage_text = mileage_el.inner_text().strip() if mileage_el else ""
        mileage = int(re.sub(r'[^\d]', '', mileage_text) or 0) if mileage_text else None

        link_el = card.query_selector("a[href]")
        url = link_el.get_attribute("href") if link_el else ""
        if url and not url.startswith("http"):
            url = f"https://www.carvana.com{url}"

        img_el = card.query_selector("img")
        image_url = img_el.get_attribute("src") if img_el else None

        year_match = re.search(r'\b(19|20)\d{2}\b', title)
        year = int(year_match.group()) if year_match else None

        external_id = url_to_id(url) if url else url_to_id(title)

        return Listing(
            source="carvana",
            external_id=external_id,
            title=title,
            price=price,
            mileage=mileage,
            year=year,
            make=make.capitalize(),
            model="",
            location="",
            url=url,
            image_url=image_url,
        )
