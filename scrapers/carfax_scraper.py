from __future__ import annotations

import re
import json
import logging
from typing import Optional

from config.settings import SearchCriteria
from db.models import Listing
from scrapers.utils import url_to_id, polite_delay

logger = logging.getLogger("car_finder.scrapers.carfax")


class CarfaxScraper:
    """Scrapes Carfax using Playwright.

    Carfax uses a MobX store that's populated client-side.
    We render the page and extract vehicle data from the DOM.
    """

    BASE_URL = "https://www.carfax.com/cars-for-sale"

    @property
    def name(self) -> str:
        return "carfax"

    def search(self, criteria: SearchCriteria) -> list[Listing]:
        all_listings = []

        for make in criteria.makes:
            logger.info("Searching Carfax for %s", make)
            try:
                listings = self._search_make(criteria, make)
                all_listings.extend(listings)
            except Exception as e:
                logger.error("Carfax search failed for %s: %s", make, e)

            if len(criteria.makes) > 1:
                polite_delay(8, 15)

        logger.info("Carfax total: %d listings", len(all_listings))
        return all_listings

    def _search_make(self, criteria: SearchCriteria, make: str) -> list[Listing]:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            logger.error("Playwright not installed")
            return []

        url = (
            f"{self.BASE_URL}"
            f"?make={make.capitalize()}"
            f"&zip={criteria.zip_code}"
            f"&radius={criteria.radius_miles}"
            f"&priceMax={criteria.max_price}"
            f"&mileageMax={criteria.max_mileage}"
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
                page.wait_for_timeout(10000)

                # Check if page content loaded (Carfax may block headless)
                body_len = page.evaluate("() => document.body.innerHTML.length")
                if body_len < 5000:
                    logger.warning(
                        "Carfax page content too small (%d bytes) — likely bot-blocked",
                        body_len,
                    )
                    return listings

                # Try to extract the MobX state
                mobx_data = page.evaluate("""
                    () => {
                        if (window.__MOBX_STATE__) {
                            return JSON.stringify(window.__MOBX_STATE__);
                        }
                        return null;
                    }
                """)

                if mobx_data:
                    listings = self._parse_mobx_state(mobx_data)
                else:
                    # Fall back to DOM scraping
                    listings = self._scrape_dom(page, make)

            except Exception as e:
                logger.error("Carfax page load failed: %s", e)
            finally:
                browser.close()

        return listings

    def _parse_mobx_state(self, mobx_json: str) -> list[Listing]:
        listings = []
        try:
            state = json.loads(mobx_json)
        except json.JSONDecodeError:
            logger.error("Failed to parse Carfax MobX state")
            return listings

        # MobX state structure varies, look for vehicle data
        for key, value in state.items():
            if isinstance(value, str) and len(value) > 100:
                try:
                    inner = json.loads(value)
                    if isinstance(inner, dict) and "listings" in inner:
                        for item in inner["listings"]:
                            listing = self._parse_listing_item(item)
                            if listing:
                                listings.append(listing)
                except (json.JSONDecodeError, TypeError):
                    continue

        return listings

    def _parse_listing_item(self, item: dict) -> Optional[Listing]:
        listing_id = str(item.get("listingId", item.get("id", "")))
        title = item.get("title", item.get("listingTitle", ""))
        price = item.get("currentPrice", item.get("price", 0))
        if isinstance(price, str):
            price = int(re.sub(r'[^\d]', '', price) or 0)
        mileage = item.get("mileage", item.get("miles"))
        if isinstance(mileage, str):
            mileage = int(re.sub(r'[^\d]', '', mileage) or 0)
        year = item.get("year")
        make = item.get("make", "")
        model = item.get("model", "")
        city = item.get("city", "")
        state = item.get("state", "")
        location = f"{city}, {state}" if city else state
        url = item.get("url", item.get("listingUrl", ""))
        if url and not url.startswith("http"):
            url = f"https://www.carfax.com{url}"
        image_url = item.get("imageUrl", item.get("primaryPhotoUrl"))

        if not listing_id:
            return None

        return Listing(
            source="carfax",
            external_id=listing_id,
            title=title or f"{year} {make} {model}",
            price=int(price) if price else 0,
            mileage=int(mileage) if mileage else None,
            year=int(year) if year else None,
            make=make,
            model=model,
            location=location,
            url=url,
            image_url=image_url,
        )

    def _scrape_dom(self, page, make: str) -> list[Listing]:
        listings = []
        cards = page.query_selector_all("[class*='srp-list-item'], [class*='vehicle-card'], [data-qa*='listing']")
        logger.info("Carfax DOM cards found: %d", len(cards))

        for card in cards:
            try:
                title_el = card.query_selector("h4, h3, [class*=title], [class*=name]")
                title = title_el.inner_text().strip() if title_el else ""
                if not title:
                    continue

                price_el = card.query_selector("[class*=price]")
                price_text = price_el.inner_text().strip() if price_el else "0"
                price = int(re.sub(r'[^\d]', '', price_text) or 0)

                mileage_el = card.query_selector("[class*=mile]")
                mileage_text = mileage_el.inner_text().strip() if mileage_el else ""
                mileage = int(re.sub(r'[^\d]', '', mileage_text) or 0) if mileage_text else None

                link_el = card.query_selector("a[href]")
                url = link_el.get_attribute("href") if link_el else ""
                if url and not url.startswith("http"):
                    url = f"https://www.carfax.com{url}"

                img_el = card.query_selector("img")
                image_url = img_el.get_attribute("src") if img_el else None

                year_match = re.search(r'\b(19|20)\d{2}\b', title)
                year = int(year_match.group()) if year_match else None

                external_id = url_to_id(url) if url else url_to_id(title)

                listings.append(
                    Listing(
                        source="carfax",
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
                )
            except Exception as e:
                logger.warning("Failed to parse Carfax DOM card: %s", e)

        return listings
