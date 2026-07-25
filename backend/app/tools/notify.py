"""send_booking_notification tool — sends booking confirmations.

Supports three notification modes (tried in order):
1. **Real email** via SMTP (smtplib) — if SMTP env vars are set AND the user
   has enabled email sending via the frontend toggle (send_email=True).
2. **Webhook POST** — if the user provided a webhook_url (e.g. Webhook.site).
3. **Mock mode** — logs the notification and returns a mock success.

SMTP env vars (set in Render/Environment):
    SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM_EMAIL

Port auto-detection:
    - Port 465  → SMTP_SSL (implicit TLS, direct encrypted connection)
    - Port 587  → SMTP + STARTTLS (upgrade plain connection to TLS)
    - Other     → SMTP + STARTTLS (default fallback)
"""

from __future__ import annotations

import json
import logging
import os
import smtplib
import ssl
import time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import httpx
from langchain_core.tools import tool

logger = logging.getLogger(__name__)


def _clean_env(key: str) -> str:
    """Read an env var and strip surrounding whitespace/quotes.

    Render's dashboard sometimes stores values with stray quotes or
    trailing whitespace which breaks SMTP auth silently.
    """
    val = os.getenv(key, "") or ""
    val = val.strip()
    # Strip a single pair of surrounding quotes (single or double)
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
        val = val[1:-1].strip()
    return val


def _smtp_configured() -> bool:
    """Return True if all required SMTP env vars are set."""
    keys = ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM_EMAIL")
    missing = [k for k in keys if not _clean_env(k)]
    if missing:
        logger.warning("SMTP not configured — missing env vars: %s", missing)
        return False
    return True


def _send_email(to_email: str, subject: str, body_text: str, body_html: str = "") -> dict:
    """Send an email via SMTP using smtplib (Python standard library).

    Auto-selects SMTP_SSL (port 465) or SMTP+STARTTLS (port 587/other).
    Retries up to 3 times on transient connection errors.

    Returns a dict with success/status_code/message.
    """
    host = _clean_env("SMTP_HOST")
    port = int(_clean_env("SMTP_PORT") or "587")
    user = _clean_env("SMTP_USER")
    password = _clean_env("SMTP_PASSWORD")
    from_email = _clean_env("SMTP_FROM_EMAIL")

    logger.info(
        "SMTP send attempt: host=%s port=%s user=%s from=%s to=%s",
        host, port, user, from_email, to_email,
    )

    if not all([host, port, user, password, from_email]):
        msg = "SMTP env vars incomplete — cannot send email."
        logger.error(msg)
        return {"success": False, "status_code": 0, "message": msg}

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = from_email
    msg["To"] = to_email
    msg.attach(MIMEText(body_text, "plain"))
    if body_html:
        msg.attach(MIMEText(body_html, "html"))

    use_ssl = (port == 465)
    max_attempts = 3

    for attempt in range(1, max_attempts + 1):
        try:
            context = ssl.create_default_context()
            if use_ssl:
                logger.info("Connecting via SMTP_SSL to %s:%s (attempt %s)", host, port, attempt)
                with smtplib.SMTP_SSL(host, port, timeout=30, context=context) as server:
                    server.login(user, password)
                    server.sendmail(from_email, [to_email], msg.as_string())
            else:
                logger.info("Connecting via SMTP+STARTTLS to %s:%s (attempt %s)", host, port, attempt)
                with smtplib.SMTP(host, port, timeout=30) as server:
                    server.ehlo()
                    server.starttls(context=context)
                    server.ehlo()
                    server.login(user, password)
                    server.sendmail(from_email, [to_email], msg.as_string())

            logger.info("Email sent successfully to %s via %s:%s", to_email, host, port)
            return {"success": True, "status_code": 250, "message": f"Email sent to {to_email}"}

        except smtplib.SMTPAuthenticationError as exc:
            logger.error("SMTP auth failed: %s", exc)
            return {
                "success": False,
                "status_code": 535,
                "message": (
                    "SMTP authentication failed. If using Gmail, ensure you use an "
                    "App Password (not your regular password) and 2FA is enabled. "
                    f"Detail: {exc}"
                ),
            }
        except smtplib.SMTPException as exc:
            logger.error("SMTP error (attempt %s/%s): %s", attempt, max_attempts, exc)
            if attempt < max_attempts:
                time.sleep(1.5 * attempt)
                continue
            return {"success": False, "status_code": 0, "message": f"SMTP error: {exc}"}
        except Exception as exc:
            logger.error("SMTP connection error (attempt %s/%s): %s", attempt, max_attempts, exc)
            if attempt < max_attempts:
                time.sleep(1.5 * attempt)
                continue
            return {"success": False, "status_code": 0, "message": f"Connection error: {exc}"}

    return {"success": False, "status_code": 0, "message": "Email failed after retries."}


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
    if send_email:
        if _smtp_configured():
            subject = "📅 Booking Confirmation — Scheduling Assistant"
            body_text = f"Hello,\n\nYour booking has been confirmed:\n\n{details}\n\n— Scheduling Assistant"
            body_html = (
                "<html><body>"
                "<h2>📅 Booking Confirmation</h2>"
                "<p>Hello,</p><p>Your booking has been confirmed:</p>"
                f"<blockquote>{details}</blockquote>"
                "<p>— Scheduling Assistant</p>"
                "</body></html>"
            )
            email_result = _send_email(email, subject, body_text, body_html)
            results.append({"mode": "email", **email_result})
        else:
            logger.warning(
                "send_email=True but SMTP not configured — skipping email. "
                "Set SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM_EMAIL."
            )
            results.append({
                "mode": "email",
                "success": False,
                "status_code": 0,
                "message": "Email requested but SMTP not configured on server.",
            })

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
