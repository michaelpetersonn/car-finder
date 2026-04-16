from __future__ import annotations

import re
from typing import Optional

from config.settings import SearchCriteria
from db.models import Listing
from scrapers.base import BaseScraper
from scrapers.utils import polite_delay, parse_price, parse_mileage


class CraigslistScraper(BaseScraper):
    API_URL = "https://sapi.craigslist.org/web/v8/postings/search/full"

    # Craigslist region to use — covers the Provo/SLC area
    REGIONS = ["provo", "saltlakecity", "ogden"]

    @property
    def name(self) -> str:
        return "craigslist"

    def search(self, criteria: SearchCriteria) -> list[Listing]:
        all_listings = []
        seen_ids = set()

        for make in criteria.makes:
            for region in self.REGIONS:
                self.logger.info("Searching Craigslist %s for %s", region, make)
                listings = self._search_region(criteria, make, region, seen_ids)
                all_listings.extend(listings)
                polite_delay(3, 6)

        self.logger.info("Craigslist total: %d listings", len(all_listings))
        return all_listings

    def _search_region(
        self,
        criteria: SearchCriteria,
        make: str,
        region: str,
        seen_ids: set,
    ) -> list[Listing]:
        params = {
            "batch": "1-0-360-0-0",
            "cc": "US",
            "lang": "en",
            "max_price": str(criteria.max_price),
            "min_price": "0",
            "max_auto_miles": str(criteria.max_mileage),
            "auto_make_model": make,
            "search_distance": str(criteria.radius_miles),
            "postal": criteria.zip_code,
            "searchPath": "cta",
        }

        try:
            response = self._make_request(self.API_URL, params=params)
            data = response.json()
        except Exception as e:
            self.logger.error("Craigslist API request failed for %s/%s: %s", region, make, e)
            return []

        return self._parse_api_response(data, make, seen_ids)

    def _parse_api_response(self, data: dict, make: str, seen_ids: set) -> list[Listing]:
        listings = []
        items = data.get("data", {}).get("items", [])

        for item in items:
            try:
                if not isinstance(item, list) or len(item) < 5:
                    continue

                posting_id = str(item[0])
                if posting_id in seen_ids:
                    continue
                seen_ids.add(posting_id)

                price = item[3] if isinstance(item[3], int) else 0
                title = item[-1] if isinstance(item[-1], str) else ""

                # Extract URL from the item data
                url_slug = ""
                for sub in item:
                    if isinstance(sub, list) and len(sub) >= 2:
                        if sub[0] == 6:
                            url_slug = sub[1]
                            break

                # Extract mileage from tagged sub-arrays
                mileage = None
                for sub in item:
                    if isinstance(sub, list) and len(sub) >= 2:
                        if sub[0] == 9:
                            mileage = sub[1] if isinstance(sub[1], int) else None
                            break

                # Extract image
                image_url = None
                for sub in item:
                    if isinstance(sub, list) and len(sub) >= 2:
                        if sub[0] == 4 and len(sub) > 1:
                            img_id = sub[1] if isinstance(sub[1], str) else ""
                            if img_id.startswith("3:"):
                                img_id = img_id[2:]
                            image_url = f"https://images.craigslist.org/{img_id}_300x300.jpg"
                            break

                # Extract location from coordinate string
                location = ""
                coord_str = item[4] if len(item) > 4 and isinstance(item[4], str) else ""

                # Parse year from title
                year = None
                year_match = re.search(r'\b(19|20)\d{2}\b', title)
                if year_match:
                    year = int(year_match.group())

                # Build URL - use the area info
                areas = data.get("data", {}).get("decode", {}).get("locations", {})
                base_url = data.get("data", {}).get("canonicalUrl", "")
                if base_url:
                    domain = base_url.split("/search/")[0].strip("/")
                    url = f"https://{domain}/cto/d/{url_slug}/{posting_id}.html"
                else:
                    url = f"https://provo.craigslist.org/cto/d/{url_slug}/{posting_id}.html"

                listings.append(
                    Listing(
                        source="craigslist",
                        external_id=posting_id,
                        title=title,
                        price=price,
                        mileage=mileage,
                        year=year,
                        make=make.capitalize(),
                        model="",
                        location=location,
                        url=url,
                        image_url=image_url,
                    )
                )
            except (IndexError, TypeError, ValueError) as e:
                self.logger.warning("Failed to parse Craigslist item: %s", e)
                continue

        return listings
