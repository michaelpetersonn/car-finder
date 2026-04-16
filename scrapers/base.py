from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Optional

from curl_cffi import requests as curl_requests
from tenacity import retry, stop_after_attempt, wait_exponential

from config.settings import SearchCriteria
from db.models import Listing


class BaseScraper(ABC):
    """Abstract base class for all car listing scrapers."""

    def __init__(self):
        self.logger = logging.getLogger(f"car_finder.scrapers.{self.name}")

    @property
    @abstractmethod
    def name(self) -> str:
        ...

    @abstractmethod
    def search(self, criteria: SearchCriteria) -> list[Listing]:
        ...

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=2, max=30),
        reraise=True,
    )
    def _make_request(
        self,
        url: str,
        params: Optional[dict] = None,
        headers: Optional[dict] = None,
        timeout: int = 30,
    ) -> curl_requests.Response:
        response = curl_requests.get(
            url, params=params, headers=headers, impersonate="chrome", timeout=timeout
        )
        response.raise_for_status()
        return response
