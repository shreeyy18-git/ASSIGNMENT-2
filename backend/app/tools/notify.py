"""send_booking_notification tool — sends booking confirmations.

Supports three notification modes (tried in order):
1. **Real email** via SMTP (smtplib) — if SMTP env vars are set AND the user
   has enabled email sending via the frontend toggle (send_email=True).
2. **Webhook POST** — if the user provided a webhook_url (e.g. Webhook.site).
3. **Mock mode** — logs the notification and returns a mock success.

SMTP env vars (set in Render/Environment):
    SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM_EMAIL
"""

from __future__ import annotations

import json
import logging
import os
import smtplib
import ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import httpx
from langchain_core.tools import tool

logger = logging.getLogger(__name__)


def _smtp_configured() -> bool:
    """Return True if all required SMTP env vars are set."""
    return all(
        os.getenv(key)
        for key in ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM_EMAIL")
    )


def _send_email(to_email: str, subject: str, body_text: str, body_html: str = "") -> dict:
    """Send an email via SMTP using smtplib (Python standard library).

    Returns a dict with success/status_code/message.
    """
    host = os.getenv("SMTP_HOST", "")
    port = int(os.getenv("SMTP_PORT", "587"))
    user = os.getenv("SMTP_USER", "")
    password = os.getenv("SMTP_PASSWORD", "")
    from_email = os.getenv("SMTP_FROM_EMAIL", "")

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = from_email
    msg["To"] = to_email
    msg.attach(MIMEText(body_text, "plain"))
    if body_html:
        msg.attach(MIMEText(body_html, "html"))

    try:
        context = ssl.create_default_context()
        with smtplib.SMTP(host, port, timeout=15) as server:
            server.starttls(context=context)
            server.login(user, password)
            server.sendmail(from_email, [to_email], msg.as_string())
        logger.info("Email sent to %s via %s:%s", to_email, host, port)
        return {"success": True, "status_code": 250, "message": f"Email sent to {to_email}"}
    except Exception as exc:
        logger.error("SMTP email failed: %s", exc)
        return {"success": False, "status_code": 0, "message": f"Email failed: {exc}"}


@tool
def send_booking_notification(
    email: str, details: str, webhook_url: str = "", send_email: bool = False
) -> dict:
    """Send a booking confirmation notification.

    Args:
        email: The recipient's email address.
        details: A human-readable summary of the booking.
        webhook_url: The webhook endpoint to POST to. If empty, no webhook is sent.
        send_email: If True and SMTP is configured, send a real email notification.

    Returns:
        A dict with ``success`` (bool), ``status_code`` (int), and
        ``message`` (str).
    """
    payload = {
        "type": "booking_confirmation",
        "email": email,
        "details": details,
    }

    results = []

    # Mode 1: Real email via SMTP
    if send_email and _smtp_configured():
        subject = "📅 Booking Confirmation — Scheduling Assistant"
        body_text = f"Hello,\n\nYour booking has been confirmed:\n\n{details}\n\n— Scheduling Assistant"
        body_html = (
            "<html><body>"
            "<h2>📅 Booking Confirmation</h2>"
            f"<p>Hello,</p><p>Your booking has been confirmed:</p>"
            f"<blockquote>{details}</blockquote>"
            "<p>— Scheduling Assistant</p>"
            "</body></html>"
        )
        email_result = _send_email(email, subject, body_text, body_html)
        results.append({"mode": "email", **email_result})

    # Mode 2: Webhook POST
    if webhook_url:
        try:
            response = httpx.post(
                webhook_url,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=10.0,
            )
            if response.status_code < 400:
                results.append({
                    "mode": "webhook",
                    "success": True,
                    "status_code": response.status_code,
                    "message": f"Webhook sent (HTTP {response.status_code}).",
                })
            else:
                results.append({
                    "mode": "webhook",
                    "success": False,
                    "status_code": response.status_code,
                    "message": f"Webhook error {response.status_code}: {response.text[:200]}",
                })
        except httpx.RequestError as exc:
            logger.error("Webhook request failed: %s", exc)
            results.append({
                "mode": "webhook",
                "success": False,
                "status_code": 0,
                "message": f"Failed to reach webhook: {exc}",
            })

    # Mode 3: Mock mode — nothing configured
    if not results:
        logger.info("[MOCK NOTIFICATION] No email/webhook configured. Logging only.")
        logger.info("Notification payload: %s", json.dumps(payload, indent=2))
        return {
            "success": True,
            "status_code": 200,
            "message": "Notification logged (mock mode — no email or webhook configured).",
            "payload": payload,
        }

    # Aggregate results
    all_success = all(r.get("success", False) for r in results)
    messages = [f"[{r['mode']}] {r['message']}" for r in results]
    return {
        "success": all_success,
        "status_code": results[0]["status_code"],
        "message": " | ".join(messages),
        "payload": payload,
        "results": results,
    }
