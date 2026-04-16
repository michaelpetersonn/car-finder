from __future__ import annotations

import logging
import smtplib
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from config.settings import EmailConfig, BATCH_SIZE
from db.models import Listing
from notifications.templates import render_email_html, render_email_text

logger = logging.getLogger("car_finder.emailer")


def send_listing_batches(
    listings: list[Listing],
    email_config: EmailConfig,
) -> list[list[Listing]]:
    """Send listings in batches of BATCH_SIZE. Returns list of successfully sent batches."""
    if not email_config.is_configured:
        logger.error("Email not configured — check .env file")
        return []

    if not listings:
        logger.info("No listings to send")
        return []

    sent_batches = []
    date_str = datetime.now().strftime("%b %d, %Y %I:%M %p")

    for i in range(0, len(listings), BATCH_SIZE):
        batch = listings[i : i + BATCH_SIZE]
        batch_num = (i // BATCH_SIZE) + 1
        total_batches = (len(listings) + BATCH_SIZE - 1) // BATCH_SIZE

        subject = f"Car Finder: {len(batch)} New Listings Found ({date_str})"
        if total_batches > 1:
            subject += f" [{batch_num}/{total_batches}]"

        html_body = render_email_html(batch, date_str)
        text_body = render_email_text(batch, date_str)

        try:
            _send_email(
                email_config=email_config,
                subject=subject,
                html_body=html_body,
                text_body=text_body,
            )
            sent_batches.append(batch)
            logger.info(
                "Sent batch %d/%d (%d listings)", batch_num, total_batches, len(batch)
            )
        except Exception as e:
            logger.error("Failed to send batch %d: %s", batch_num, e)

    return sent_batches


def _send_email(
    email_config: EmailConfig,
    subject: str,
    html_body: str,
    text_body: str,
):
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = email_config.gmail_address
    msg["To"] = email_config.recipient_email

    msg.attach(MIMEText(text_body, "plain"))
    msg.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP("smtp.gmail.com", 587) as server:
        server.starttls()
        server.login(email_config.gmail_address, email_config.gmail_app_password)
        server.send_message(msg)
