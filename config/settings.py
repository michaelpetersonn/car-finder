from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import List

from dotenv import load_dotenv

load_dotenv()


@dataclass
class SearchCriteria:
    makes: List[str] = field(default_factory=lambda: ["toyota", "honda", "hyundai"])
    max_price: int = 10000
    max_mileage: int = 180000
    zip_code: str = "84606"
    radius_miles: int = 50


@dataclass
class TelegramConfig:
    bot_token: str = ""
    chat_id: str = ""

    def __post_init__(self):
        self.bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "")
        self.chat_id = os.getenv("TELEGRAM_CHAT_ID", "")

    @property
    def is_configured(self) -> bool:
        return bool(self.bot_token and self.chat_id)


BATCH_SIZE = 10
DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "listings.db")
LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
