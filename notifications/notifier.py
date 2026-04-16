from __future__ import annotations

import logging
import os
import subprocess
import webbrowser
from datetime import datetime

from curl_cffi import requests as curl_requests

from config.settings import TelegramConfig, BATCH_SIZE
from db.models import Listing
from notifications.templates import render_email_html, format_price, format_mileage

logger = logging.getLogger("car_finder.notifier")


def notify_listings(listings: list[Listing]) -> list[Listing]:
    """Send Telegram + macOS notifications and save an HTML report.

    Returns the list of listings that were successfully notified.
    """
    if not listings:
        logger.info("No listings to notify about")
        return []

    date_str = datetime.now().strftime("%b %d, %Y %I:%M %p")
    telegram = TelegramConfig()

    # 1. Send Telegram notifications
    if telegram.is_configured:
        _send_telegram_notifications(listings, telegram, date_str)
    else:
        logger.warning("Telegram not configured — set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env")

    # 2. macOS desktop notification (summary only)
    _send_macos_notification(
        title="Car Finder",
        message=f"{len(listings)} new listings found!",
        subtitle="Toyota & Honda under $10k near Provo",
    )

    # 3. Save HTML report
    html = render_email_html(listings, date_str)
    report_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
    os.makedirs(report_dir, exist_ok=True)
    report_path = os.path.join(report_dir, "latest_listings.html")

    with open(report_path, "w") as f:
        f.write(html)

    webbrowser.open(f"file://{report_path}")
    logger.info("Opened HTML report with %d listings at %s", len(listings), report_path)

    return listings


def _send_telegram_notifications(
    listings: list[Listing],
    config: TelegramConfig,
    date_str: str,
):
    """Send top 5 cheapest listings to Telegram (limit messages per run)."""
    MAX_MESSAGES = 5

    # Sort by price (best deals first)
    sorted_listings = sorted(listings, key=lambda l: l.price if l.price else 999999)
    top_listings = sorted_listings[:MAX_MESSAGES]

    # Summary message
    _send_telegram_message(
        config,
        f"🚗 <b>Car Finder: {len(listings)} new listings found</b>\n"
        f"📍 Toyota &amp; Honda under $10k near Provo\n"
        f"🕐 {date_str}\n\n"
        f"Showing top {len(top_listings)} best deals 👇",
    )

    # One message per listing
    for listing in top_listings:
        price = format_price(listing.price)
        mileage = format_mileage(listing.mileage)
        source = listing.source.replace("autotempest:", "")

        message = (
            f"<a href=\"{listing.url}\">{listing.title}</a>\n"
            f"💰 {price} | 📏 {mileage}\n"
            f"📍 {listing.location or 'N/A'} | 🔗 {source}"
        )
        _send_telegram_message(config, message)

    if len(listings) > MAX_MESSAGES:
        _send_telegram_message(
            config,
            f"📋 +{len(listings) - MAX_MESSAGES} more listings saved — "
            f"check the full report on your Mac",
        )

    logger.info("Sent top %d of %d listings to Telegram", len(top_listings), len(listings))


def _send_telegram_message(config: TelegramConfig, text: str) -> bool:
    """Send a single message via Telegram Bot API."""
    url = f"https://api.telegram.org/bot{config.bot_token}/sendMessage"
    payload = {
        "chat_id": config.chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }

    try:
        r = curl_requests.post(url, json=payload, timeout=10)
        if r.status_code == 200:
            return True
        else:
            logger.error("Telegram API error %d: %s", r.status_code, r.text[:200])
            return False
    except Exception as e:
        logger.error("Telegram send failed: %s", e)
        return False


def _send_macos_notification(title: str, message: str, subtitle: str = ""):
    """Send a native macOS notification using osascript."""
    script = f'display notification "{_escape(message)}"'
    if title:
        script += f' with title "{_escape(title)}"'
    if subtitle:
        script += f' subtitle "{_escape(subtitle)}"'

    try:
        subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            timeout=10,
        )
    except Exception as e:
        logger.warning("Failed to send macOS notification: %s", e)


def _escape(text: str) -> str:
    """Escape special characters for AppleScript strings."""
    return text.replace("\\", "\\\\").replace('"', '\\"')
