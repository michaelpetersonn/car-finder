from __future__ import annotations

from config.settings import SearchCriteria
from db.models import Listing
from scrapers.base import BaseScraper
from scrapers.utils import polite_delay


class CarGurusScraper(BaseScraper):
    API_URL = "https://www.cargurus.com/Cars/searchResults.action"

    # CarGurus make entity IDs
    MAKE_IDS = {
        "toyota": "m7",
        "honda": "m8",
        "hyundai": "m26",
    }

    @property
    def name(self) -> str:
        return "cargurus"

    def search(self, criteria: SearchCriteria) -> list[Listing]:
        all_listings = []

        for make in criteria.makes:
            make_id = self.MAKE_IDS.get(make.lower())
            if not make_id:
                self.logger.warning("Unknown CarGurus make ID for: %s", make)
                continue

            self.logger.info("Searching CarGurus for %s (entity=%s)", make, make_id)
            listings = self._search_make(criteria, make_id)
            all_listings.extend(listings)

            if len(criteria.makes) > 1:
                polite_delay(5, 8)

        self.logger.info("CarGurus total: %d listings", len(all_listings))
        return all_listings

    def _search_make(self, criteria: SearchCriteria, make_id: str) -> list[Listing]:
        params = {
            "zip": criteria.zip_code,
            "inventorySearchWidgetType": "AUTO",
            "maxPrice": str(criteria.max_price),
            "maxMileage": str(criteria.max_mileage),
            "distance": str(criteria.radius_miles),
            "entitySelectingHelper.selectedEntity": make_id,
            "sortDir": "ASC",
            "sortType": "DEAL_SCORE",
        }
        headers = {
            "Accept": "application/json",
            "Referer": "https://www.cargurus.com/",
        }

        try:
            response = self._make_request(self.API_URL, params=params, headers=headers)
        except Exception as e:
            self.logger.error("CarGurus request failed: %s", e)
            return []

        try:
            data = response.json()
        except Exception:
            self.logger.error("CarGurus response is not valid JSON")
            return []

        if not isinstance(data, list):
            self.logger.warning("CarGurus response is not a list, got: %s", type(data))
            return []

        return self._parse_listings(data)

    def _parse_listings(self, items: list) -> list[Listing]:
        listings = []

        for item in items:
            try:
                listing_id = str(item.get("id", ""))
                if not listing_id:
                    continue

                price = int(item.get("price", 0))
                mileage = item.get("mileage")
                year = item.get("carYear")
                make = item.get("makeName", "")
                model = item.get("modelName", "")
                trim = item.get("trimName", "")
                title = item.get("listingTitle", f"{year} {make} {model}")

                city = item.get("sellerCity", "")
                region = item.get("sellerRegion", "")
                if city and region and region not in city:
                    location = f"{city}, {region}"
                elif city:
                    location = city
                else:
                    location = region

                # Build listing URL
                url = f"https://www.cargurus.com/Cars/inventorylisting/viewDetailsFilterViewInventoryListing.action?entitySelectingHelper.selectedEntity={listing_id}"

                # Image URL
                pic_data = item.get("originalPictureData", {})
                image_url = pic_data.get("url") if isinstance(pic_data, dict) else None

                listings.append(
                    Listing(
                        source="cargurus",
                        external_id=listing_id,
                        title=title,
                        price=price,
                        mileage=mileage,
                        year=year,
                        make=make,
                        model=model,
                        location=location,
                        url=url,
                        image_url=image_url,
                    )
                )
            except (KeyError, TypeError, ValueError) as e:
                self.logger.warning("Failed to parse CarGurus listing: %s", e)
                continue

        return listings
