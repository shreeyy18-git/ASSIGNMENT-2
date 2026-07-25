"""send_booking_notification tool — sends booking confirmations.

Supports multiple notification modes (tried in order):
1. **HTTP email API** (Resend) — if RESEND_API_KEY is set AND send_email=True.
   This works on Render Free Tier because it uses HTTPS (port 443) instead
   of blocked SMTP ports (25/465/587).
2. **SMTP email** (smtplib) — if SMTP_* env vars are set AND send_email=True.
   Works locally and on hosts that allow outbound SMTP.
3. **Webhook POST** — if the user provided a webhook_url.
4. **Mock mode** — logs the notification and returns a mock success.

Email env vars (set on Render for HTTP API mode):
    RESEND_API_KEY — get a free key at https://resend.com/api-keys
    RESEND_FROM_EMAIL — verified sender email (e.g. onboarding@resend.dev
                        or your custom domain)

SMTP env vars (for local / non-Render hosts):
    SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM_EMAIL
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

# Resend HTTP API endpoint
RESEND_API_URL = "https://api.resend.com/emails"


def _clean_env(key: str) -> str:
    """Read an env var and strip surrounding whitespace/quotes.

    Render's dashboard sometimes stores values with stray quotes or
    trailing whitespace which breaks auth silently.
    """
    val = os.getenv(key, "") or ""
    val = val.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
        val = val[1:-1].strip()
    return val


# ---------------------------------------------------------------------------
# HTTP email API (Resend) — works on Render Free Tier
# ---------------------------------------------------------------------------

def _resend_configured() -> bool:
    """Return True if RESEND_API_KEY and RESEND_FROM_EMAIL are set."""
    keys = ("RESEND_API_KEY", "RESEND_FROM_EMAIL")
    missing = [k for k in keys if not _clean_env(k)]
    if missing:
        return False
    return True


def _send_email_resend(to_email: str, subject: str, body_text: str, body_html: str = "") -> dict:
    """Send an email via Resend's HTTP API (uses HTTPS port 443).

    This bypasses Render's SMTP port block entirely.
    """
    api_key = _clean_env("RESEND_API_KEY")
    from_email = _clean_env("RESEND_FROM_EMAIL")

    logger.info("Resend send attempt: from=%s to=%s", from_email, to_email)

    payload = {
        "from": from_email,
        "to": [to_email],
        "subject": subject,
        "text": body_text,
    }
    if body_html:
        payload["html"] = body_html

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    max_attempts = 3
    for attempt in range(1, max_attempts + 1):
        try:
            logger.info("Posting to Resend API (attempt %s)", attempt)
            response = httpx.post(
                RESEND_API_URL,
                json=payload,
                headers=headers,
                timeout=30.0,
            )
            if response.status_code in (200, 201):
                data = response.json()
                logger.info("Resend email sent to %s — id=%s", to_email, data.get("id"))
                return {"success": True, "status_code": 250, "message": f"Email sent to {to_email} via Resend"}
            else:
                error_detail = response.text[:300]
                logger.error("Resend API error %s: %s", response.status_code, error_detail)
                # 4xx errors are not retryable (bad key, unverified domain, etc.)
                if 400 <= response.status_code < 500:
                    return {
                        "success": False,
                        "status_code": response.status_code,
                        "message": f"Resend API error {response.status_code}: {error_detail}",
                    }
                # 5xx — retry
                if attempt < max_attempts:
                    time.sleep(1.5 * attempt)
                    continue
                return {
                    "success": False,
                    "status_code": response.status_code,
                    "message": f"Resend API error {response.status_code}: {error_detail}",
                }
        except httpx.RequestError as exc:
            logger.error("Resend request error (attempt %s/%s): %s", attempt, max_attempts, exc)
            if attempt < max_attempts:
                time.sleep(1.5 * attempt)
                continue
            return {"success": False, "status_code": 0, "message": f"Resend connection error: {exc}"}

    return {"success": False, "status_code": 0, "message": "Resend email failed after retries."}


# ---------------------------------------------------------------------------
# SMTP email (smtplib) — works locally / on hosts that allow SMTP
# ---------------------------------------------------------------------------

def _smtp_configured() -> bool:
    """Return True if all required SMTP env vars are set."""
    keys = ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM_EMAIL")
    missing = [k for k in keys if not _clean_env(k)]
    if missing:
        return False
    return True


def _send_email_smtp(to_email: str, subject: str, body_text: str, body_html: str = "") -> dict:
    """Send an email via SMTP using smtplib (Python standard library).

    Auto-selects SMTP_SSL (port 465) or SMTP+STARTTLS (port 587/other).
    Retries up to 3 times on transient connection errors.
    """
    host = _clean_env("SMTP_HOST")
    port = int(_clean_env("SMTP_PORT") or "587")
    user = _clean_env("SMTP_USER")
    password = _clean_env("SMTP_PASSWORD")
    from_email = _clean_env("SMTP_FROM_EMAIL")

    logger.info("SMTP send attempt: host=%s port=%s user=%s to=%s", host, port, user, to_email)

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

            logger.info("SMTP email sent to %s via %s:%s", to_email, host, port)
            return {"success": True, "status_code": 250, "message": f"Email sent to {to_email}"}

        except smtplib.SMTPAuthenticationError as exc:
            logger.error("SMTP auth failed: %s", exc)
            return {
                "success": False,
                "status_code": 535,
                "message": (
                    "SMTP authentication failed. If using Gmail, use an App Password. "
                    f"Detail: {exc}"
                ),
            }
        except Exception as exc:
            logger.error("SMTP error (attempt %s/%s): %s", attempt, max_attempts, exc)
            if attempt < max_attempts:
                time.sleep(1.5 * attempt)
                continue
            return {"success": False, "status_code": 0, "message": f"SMTP error: {exc}"}

    return {"success": False, "status_code": 0, "message": "SMTP email failed after retries."}


# ---------------------------------------------------------------------------
# Unified email sender — tries HTTP API first, then SMTP
# ---------------------------------------------------------------------------

def _send_email(to_email: str, subject: str, body_text: str, body_html: str = "") -> dict:
    """Send an email using the best available method.

    Priority:
    1. Resend HTTP API (works on Render Free Tier — uses HTTPS port 443)
    2. SMTP (works locally — blocked on Render Free Tier)
    """
    if _resend_configured():
        return _send_email_resend(to_email, subject, body_text, body_html)
    if _smtp_configured():
        return _send_email_smtp(to_email, subject, body_text, body_html)
    return {
        "success": False,
        "status_code": 0,
        "message": (
            "No email provider configured. Set RESEND_API_KEY + RESEND_FROM_EMAIL "
            "(recommended for Render) or SMTP_* env vars (for local)."
        ),
    }


def _email_configured() -> bool:
    """Return True if any email provider is configured."""
    return _resend_configured() or _smtp_configured()


@tool
def send_booking_notification(
    email: str, details: str, webhook_url: str = "", send_email: bool = False
) -> dict:
    """Send a booking confirmation notification.

    Args:
        email: The recipient's email address.
        details: A human-readable summary of the booking.
        webhook_url: The webhook endpoint to POST to. If empty, no webhook is sent.
        send_email: If True and email is configured, send a real email notification.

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

    # Mode 1: Real email (Resend HTTP API or SMTP)
    if send_email:
        if _email_configured():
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
                "send_email=True but no email provider configured. "
                "Set RESEND_API_KEY + RESEND_FROM_EMAIL (for Render) or "
                "SMTP_HOST/PORT/USER/PASSWORD/FROM_EMAIL (for local)."
            )
            results.append({
                "mode": "email",
                "success": False,
                "status_code": 0,
                "message": "Email requested but no provider configured on server.",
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
