from __future__ import annotations

import hashlib
import random
import time
from typing import Optional

USER_AGENTS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 Edg/124.0.0.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15",
]


def random_user_agent() -> str:
    return random.choice(USER_AGENTS)


def polite_delay(min_seconds: float = 3.0, max_seconds: float = 8.0):
    time.sleep(random.uniform(min_seconds, max_seconds))


def url_to_id(url: str) -> str:
    return hashlib.md5(url.encode()).hexdigest()


def parse_price(text: str) -> Optional[int]:
    """Extract a numeric price from text like '$7,500' or '7500'."""
    if not text:
        return None
    cleaned = ""
    for ch in text:
        if ch.isdigit():
            cleaned += ch
    if cleaned:
        return int(cleaned)
    return None


def parse_mileage(text: str) -> Optional[int]:
    """Extract numeric mileage from text like '142,000 mi' or '142000'."""
    if not text:
        return None
    cleaned = ""
    for ch in text:
        if ch.isdigit():
            cleaned += ch
    if cleaned:
        val = int(cleaned)
        if val > 1_000_000:
            return None
        return val
    return None
