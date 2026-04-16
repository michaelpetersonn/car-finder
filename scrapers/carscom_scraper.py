from __future__ import annotations

import json
from bs4 import BeautifulSoup

from config.settings import SearchCriteria
from db.models import Listing
from scrapers.base import BaseScraper
from scrapers.utils import polite_delay


class CarsComScraper(BaseScraper):
    BASE_URL = "https://www.cars.com/shopping/results/"

    @property
    def name(self) -> str:
        return "cars.com"

    def search(self, criteria: SearchCriteria) -> list[Listing]:
        all_listings = []
        for make in criteria.makes:
            self.logger.info("Searching Cars.com for %s", make)
            listings = self._search_make(criteria, make)
            all_listings.extend(listings)
            if len(criteria.makes) > 1:
                polite_delay(3, 6)
        self.logger.info("Cars.com total: %d listings", len(all_listings))
        return all_listings

    def _search_make(self, criteria: SearchCriteria, make: str) -> list[Listing]:
        listings = []
        page = 1
        max_pages = 10

        while page <= max_pages:
            params = {
                "stock_type": "used",
                "makes[]": make,
                "zip": criteria.zip_code,
                "maximum_distance": str(criteria.radius_miles),
                "list_price_max": str(criteria.max_price),
                "mileage_max": str(criteria.max_mileage),
                "page_size": "20",
                "page": str(page),
            }

            try:
                response = self._make_request(self.BASE_URL, params=params)
            except Exception as e:
                self.logger.error("Cars.com request failed (page %d): %s", page, e)
                break

            page_listings = self._parse_response(response.text)
            if not page_listings:
                break

            listings.extend(page_listings)
            self.logger.debug("Page %d: %d listings", page, len(page_listings))

            page += 1
            if page <= max_pages:
                polite_delay(3, 6)

        return listings

    def _parse_response(self, html: str) -> list[Listing]:
        soup = BeautifulSoup(html, "lxml")
        listings = []

        cards = soup.find_all("fuse-card", attrs={"data-vehicle-details": True})
        for card in cards:
            try:
                data = json.loads(card["data-vehicle-details"])
                listing_id = card.get("data-listing-id", "")
                price = int(data.get("price", 0)) if data.get("price") else None
                mileage = int(data.get("mileage", 0)) if data.get("mileage") else None
                year = int(data.get("year", 0)) if data.get("year") else None
                make = data.get("make", "")
                model = data.get("model", "")
                trim = data.get("trim", "")

                title = f"{year} {make} {model}"
                if trim:
                    title += f" {trim}"

                url = f"https://www.cars.com/vehicledetail/{listing_id}/"
                image_url = data.get("primaryThumbnail")

                seller_zip = data.get("seller", {}).get("zip", "")

                if price and price <= 0:
                    continue

                listings.append(
                    Listing(
                        source="cars.com",
                        external_id=listing_id,
                        title=title,
                        price=price or 0,
                        mileage=mileage,
                        year=year,
                        make=make,
                        model=model,
                        location=seller_zip,
                        url=url,
                        image_url=image_url,
                    )
                )
            except (json.JSONDecodeError, KeyError, ValueError) as e:
                self.logger.warning("Failed to parse Cars.com card: %s", e)
                continue

        return listings
