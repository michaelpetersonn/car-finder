from __future__ import annotations

import logging
from typing import Optional

from curl_cffi import requests as curl_requests
from tenacity import retry, stop_after_attempt, wait_exponential

from config.settings import SearchCriteria
from db.models import Listing
from scrapers.utils import polite_delay

logger = logging.getLogger("car_finder.scrapers.ksl")


class KSLScraper:
    """Scrapes KSL Cars (cars.ksl.com) — Utah's biggest classifieds site."""

    API_URL = "https://cars.ksl.com/nextjs-api/proxy"
    ENDPOINT = "/classifieds/cars/search/searchByUrlParams"

    @property
    def name(self) -> str:
        return "ksl"

    def search(self, criteria: SearchCriteria) -> list[Listing]:
        all_listings = []

        for make in criteria.makes:
            logger.info("Searching KSL for %s", make)
            listings = self._search_make(criteria, make)
            all_listings.extend(listings)

            if len(criteria.makes) > 1:
                polite_delay(3, 6)

        logger.info("KSL total: %d listings", len(all_listings))
        return all_listings

    def _search_make(self, criteria: SearchCriteria, make: str) -> list[Listing]:
        listings = []
        page = 0
        max_pages = 10
        per_page = 24

        while page < max_pages:
            body = [
                "make", make.capitalize(),
                "priceTo", str(criteria.max_price),
                "mileageTo", str(criteria.max_mileage),
                "zip", criteria.zip_code,
                "miles", str(criteria.radius_miles),
                "page", str(page),
                "perPage", str(per_page),
                "newUsed", "Used",
            ]

            try:
                data = self._make_request(body)
            except Exception as e:
                logger.error("KSL request failed (page %d): %s", page, e)
                break

            items = data.get("data", {}).get("items", [])
            if not items:
                break

            for item in items:
                listing = self._parse_item(item)
                if listing:
                    listings.append(listing)

            logger.debug("KSL page %d: %d items", page, len(items))

            # Stop if we got fewer than a full page
            if len(items) < per_page:
                break

            page += 1
            polite_delay(3, 6)

        return listings

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=2, max=30),
        reraise=True,
    )
    def _make_request(self, body: list) -> dict:
        payload = {
            "endpoint": self.ENDPOINT,
            "options": {"body": body},
        }
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Referer": "https://cars.ksl.com/search",
            "Origin": "https://cars.ksl.com",
        }

        response = curl_requests.post(
            self.API_URL,
            json=payload,
            headers=headers,
            impersonate="chrome",
            timeout=30,
        )
        response.raise_for_status()
        return response.json()

    def _parse_item(self, item: dict) -> Optional[Listing]:
        try:
            listing_id = str(item.get("id", ""))
            if not listing_id:
                return None

            price = item.get("price", 0)
            if not price or price <= 0:
                return None

            make = item.get("make", "")
            model = item.get("model", "")
            year = item.get("makeYear")
            mileage = item.get("mileage")
            trim = item.get("trim", "")

            title = f"{year} {make} {model}"
            if trim:
                title += f" {trim}"

            city = item.get("city", "")
            state = item.get("state", "")
            location = f"{city}, {state}" if city else state

            url = f"https://cars.ksl.com/listing/{listing_id}"

            # Parse photo URL
            image_url = None
            photos = item.get("photo", [])
            if photos and isinstance(photos[0], str):
                import json as json_mod
                try:
                    photo_data = json_mod.loads(photos[0])
                    image_url = photo_data.get("id", "")
                except (json_mod.JSONDecodeError, TypeError):
                    pass

            return Listing(
                source="ksl",
                external_id=listing_id,
                title=title.strip(),
                price=int(price),
                mileage=int(mileage) if mileage else None,
                year=int(year) if year else None,
                make=make,
                model=model,
                location=location,
                url=url,
                image_url=image_url,
            )
        except (KeyError, TypeError, ValueError) as e:
            logger.warning("Failed to parse KSL item: %s", e)
            return None
