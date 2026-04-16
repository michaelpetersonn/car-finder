from __future__ import annotations

import logging
import os
import sqlite3
from datetime import datetime

from db.models import Listing

logger = logging.getLogger("car_finder.db")

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS listings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    title TEXT NOT NULL,
    price INTEGER,
    mileage INTEGER,
    year INTEGER,
    make TEXT,
    model TEXT,
    location TEXT,
    url TEXT NOT NULL,
    image_url TEXT,
    scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    email_sent BOOLEAN DEFAULT 0,
    UNIQUE(source, external_id)
);
"""

CREATE_INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_email_sent ON listings(email_sent);",
    "CREATE INDEX IF NOT EXISTS idx_scraped_at ON listings(scraped_at);",
]


class Database:
    def __init__(self, db_path: str):
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.db_path = db_path
        self._init_db()

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._get_conn() as conn:
            conn.execute(CREATE_TABLE)
            for idx in CREATE_INDEXES:
                conn.execute(idx)
        logger.info("Database initialized at %s", self.db_path)

    def insert_listings(self, listings: list[Listing]) -> list[Listing]:
        """Insert listings, returning only the newly inserted ones (not duplicates)."""
        new_listings = []
        with self._get_conn() as conn:
            for listing in listings:
                try:
                    cursor = conn.execute(
                        """INSERT OR IGNORE INTO listings
                           (source, external_id, title, price, mileage, year, make, model, location, url, image_url, scraped_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            listing.source,
                            listing.external_id,
                            listing.title,
                            listing.price,
                            listing.mileage,
                            listing.year,
                            listing.make,
                            listing.model,
                            listing.location,
                            listing.url,
                            listing.image_url,
                            listing.scraped_at.isoformat(),
                        ),
                    )
                    if cursor.rowcount > 0:
                        listing.id = cursor.lastrowid
                        new_listings.append(listing)
                except sqlite3.Error as e:
                    logger.error("Failed to insert listing %s: %s", listing.external_id, e)
        logger.info("Inserted %d new listings (of %d total)", len(new_listings), len(listings))
        return new_listings

    def get_unsent_listings(self) -> list[Listing]:
        """Fetch all listings that haven't been emailed yet."""
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM listings WHERE email_sent = 0 ORDER BY scraped_at DESC"
            ).fetchall()
        return [
            Listing(
                id=row["id"],
                source=row["source"],
                external_id=row["external_id"],
                title=row["title"],
                price=row["price"],
                mileage=row["mileage"],
                year=row["year"],
                make=row["make"],
                model=row["model"],
                location=row["location"],
                url=row["url"],
                image_url=row["image_url"],
                scraped_at=datetime.fromisoformat(row["scraped_at"]),
            )
            for row in rows
        ]

    def mark_as_sent(self, listing_ids: list[int]):
        """Mark listings as emailed."""
        if not listing_ids:
            return
        placeholders = ",".join("?" for _ in listing_ids)
        with self._get_conn() as conn:
            conn.execute(
                f"UPDATE listings SET email_sent = 1 WHERE id IN ({placeholders})",
                listing_ids,
            )
        logger.info("Marked %d listings as sent", len(listing_ids))
