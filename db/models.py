from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class Listing:
    source: str
    external_id: str
    title: str
    price: int
    url: str
    mileage: Optional[int] = None
    year: Optional[int] = None
    make: str = ""
    model: str = ""
    location: str = ""
    image_url: Optional[str] = None
    scraped_at: datetime = None
    id: Optional[int] = None

    def __post_init__(self):
        if self.scraped_at is None:
            self.scraped_at = datetime.now()
