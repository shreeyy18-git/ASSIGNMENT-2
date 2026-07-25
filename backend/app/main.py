"""FastAPI application entry point.

Exposes the LangGraph scheduling workflow over a REST API with SQLite-backed
conversation persistence and user authentication (register/login).
"""

from __future__ import annotations

import logging
import uuid

import httpx
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .auth import get_current_user, login_user, logout_user, register_user
from .config import get_settings
from .db import delete_user_thread, get_user_threads, init_db, save_user_thread
from .graph import delete_thread_history, get_history, invoke_graph
from .schemas import (
    AuthResponse,
    ChatRequest,
    ChatResponse,
    HealthResponse,
    HistoryResponse,
    LoginRequest,
    LogoutResponse,
    RegisterRequest,
    ThreadResponse,
    UserThreadsResponse,
    WebhookTestRequest,
    WebhookTestResponse,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

settings = get_settings()

app = FastAPI(
    title="Multi-Agent Scheduling Assistant",
    description="LangGraph-powered multi-agent calendar booking API with user authentication",
    version="2.0.0",
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _startup() -> None:
    """Initialize the database and log email config status on startup."""
    init_db()
    logger.info("Database initialized at startup")

    # Email provider diagnostic — helps debug email issues on Render
    import os as _os

    # Resend (HTTP API — works on Render Free Tier)
    resend_keys = ("RESEND_API_KEY", "RESEND_FROM_EMAIL")
    resend_vals = {k: ("***set***" if _os.getenv(k) else "<MISSING>") for k in resend_keys}
    resend_ok = all(_os.getenv(k) for k in resend_keys)
    logger.info("Resend (HTTP API) env status: %s", resend_vals)

    # SMTP (blocked on Render Free Tier, works locally)
    smtp_keys = ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM_EMAIL")
    smtp_vals = {k: ("***set***" if _os.getenv(k) else "<MISSING>") for k in smtp_keys}
    smtp_ok = all(_os.getenv(k) for k in smtp_keys)
    logger.info("SMTP env status: %s", smtp_vals)

    if resend_ok:
        logger.info("✅ Email ENABLED via Resend HTTP API (works on Render Free Tier).")
    elif smtp_ok:
        logger.info("✅ Email ENABLED via SMTP (works locally — may be blocked on Render Free Tier).")
    else:
        logger.warning(
            "❌ Email NOT configured. For Render, set RESEND_API_KEY + RESEND_FROM_EMAIL. "
            "For local, set SMTP_HOST/PORT/USER/PASSWORD/FROM_EMAIL."
        )


# ---------------------------------------------------------------------------
# Health (public)
# ---------------------------------------------------------------------------

@app.get("/api/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Health check endpoint for Render."""
    return HealthResponse(status="ok", service="scheduling-assistant-api")


# ---------------------------------------------------------------------------
# Auth endpoints (public)
# ---------------------------------------------------------------------------

@app.post("/api/register", response_model=AuthResponse)
async def register(request: RegisterRequest) -> AuthResponse:
    """Register a new user account."""
    try:
        result = register_user(request.email, request.password)
        logger.info("User registered: %s", request.email)
        return AuthResponse(token=result["token"], email=result["email"])
    except ValueError as exc:
        from fastapi import HTTPException, status

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@app.post("/api/login", response_model=AuthResponse)
async def login(request: LoginRequest) -> AuthResponse:
    """Login an existing user."""
    try:
        result = login_user(request.email, request.password)
        logger.info("User logged in: %s", request.email)
        return AuthResponse(token=result["token"], email=result["email"])
    except ValueError as exc:
        from fastapi import HTTPException, status

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        )


@app.post("/api/logout", response_model=LogoutResponse)
async def logout(user: dict = Depends(get_current_user)) -> LogoutResponse:
    """Logout the current user (deletes the session)."""
    logout_user(user["token"])
    logger.info("User logged out: %s", user["email"])
    return LogoutResponse(message="Logged out successfully.")


# ---------------------------------------------------------------------------
# Authenticated endpoints
# ---------------------------------------------------------------------------

@app.post("/api/thread", response_model=ThreadResponse)
async def create_thread(user: dict = Depends(get_current_user)) -> ThreadResponse:
    """Create a new conversation thread for the authenticated user."""
    thread_id = str(uuid.uuid4())
    save_user_thread(user["email"], thread_id)
    logger.info("Created new thread %s for user %s", thread_id, user["email"])
    return ThreadResponse(thread_id=thread_id)


@app.get("/api/threads", response_model=UserThreadsResponse)
async def list_user_threads(user: dict = Depends(get_current_user)) -> UserThreadsResponse:
    """List all conversation threads for the authenticated user."""
    threads = get_user_threads(user["email"])
    return UserThreadsResponse(email=user["email"], threads=threads)


@app.delete("/api/thread/{thread_id}")
async def delete_thread(thread_id: str, user: dict = Depends(get_current_user)) -> dict:
    """Delete a conversation thread and its persisted history.

    Removes the thread from the user_threads table and clears all
    checkpointed conversation state for that thread.
    """
    deleted = delete_user_thread(user["email"], thread_id)
    if not deleted:
        return {"success": False, "message": "Thread not found or not owned by user"}

    delete_thread_history(thread_id)
    logger.info("Deleted thread %s for user %s", thread_id, user["email"])
    return {"success": True, "message": "Thread deleted"}


@app.post("/api/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    user: dict = Depends(get_current_user),
) -> ChatResponse:
    """Send a message to the scheduling assistant.

    The message is processed by the LangGraph state machine (Triage Agent →
    Booking Specialist). Conversation state is persisted via SqliteSaver
    keyed by thread_id. The authenticated user's email is auto-injected
    into booking tools.
    """
    logger.info(
        "Chat request from %s on thread %s: %s",
        user["email"],
        request.thread_id,
        request.message[:100],
    )

    try:
        result = invoke_graph(
            thread_id=request.thread_id,
            message=request.message,
            webhook_url=request.webhook_url,
            user_email=user["email"],
            send_email=request.send_email,
        )

        # Extract the last AI message as the reply
        messages = result.get("messages", [])
        reply = ""
        for msg in reversed(messages):
            if msg.type == "ai":
                reply = msg.content if isinstance(msg.content, str) else str(msg.content)
                break

        pending_booking = result.get("pending_booking")

        return ChatResponse(
            thread_id=request.thread_id,
            reply=reply,
            pending_booking=pending_booking,
        )
    except Exception as exc:
        logger.exception("Error processing chat request")
        return ChatResponse(
            thread_id=request.thread_id,
            reply=f"I apologize, but an error occurred while processing your request: {exc}",
            pending_booking=None,
        )


@app.get("/api/history/{thread_id}", response_model=HistoryResponse)
async def get_thread_history(
    thread_id: str,
    user: dict = Depends(get_current_user),
) -> HistoryResponse:
    """Retrieve the conversation history for a thread.

    Only returns history if the thread belongs to the authenticated user.
    """
    # Verify the thread belongs to this user
    user_threads = get_user_threads(user["email"])
    if thread_id not in user_threads:
        from fastapi import HTTPException, status

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this conversation.",
        )

    messages = get_history(thread_id)
    return HistoryResponse(thread_id=thread_id, messages=messages)


@app.post("/api/test-webhook", response_model=WebhookTestResponse)
async def test_webhook(
    request: WebhookTestRequest,
    user: dict = Depends(get_current_user),
) -> WebhookTestResponse:
    """Test a webhook URL by sending a test payload."""
    payload = {
        "type": "webhook_test",
        "message": "This is a test notification from the Scheduling Assistant.",
        "user": user["email"],
    }

    try:
        response = httpx.post(
            request.webhook_url,
            json=payload,
            headers={"Content-Type": "application/json"},
            timeout=10.0,
        )
        if response.status_code < 400:
            return WebhookTestResponse(
                success=True,
                message=f"Webhook test successful (HTTP {response.status_code}).",
                status_code=response.status_code,
            )
        return WebhookTestResponse(
            success=False,
            message=f"Webhook returned error status {response.status_code}.",
            status_code=response.status_code,
        )
    except httpx.RequestError as exc:
        return WebhookTestResponse(
            success=False,
            message=f"Failed to reach webhook: {exc}",
            status_code=0,
        )


# ---------------------------------------------------------------------------
# Email test endpoint (authenticated) — debug email on the deployed server
# ---------------------------------------------------------------------------

@app.post("/api/test-email")
async def test_email(user: dict = Depends(get_current_user)) -> dict:
    """Send a test email to the logged-in user to verify email configuration.

    Uses whichever provider is configured (Resend HTTP API or SMTP).
    Useful for debugging email issues on Render — check the response and
    server logs for detailed error messages.
    """
    from .tools.notify import _email_configured, _send_email

    if not _email_configured():
        return {
            "success": False,
            "message": (
                "No email provider configured. For Render, set RESEND_API_KEY + "
                "RESEND_FROM_EMAIL. For local, set SMTP_HOST/PORT/USER/PASSWORD/FROM_EMAIL."
            ),
        }

    subject = "🧪 Test Email — Scheduling Assistant"
    body_text = (
        f"Hello {user['email']},\n\n"
        "This is a test email from the Scheduling Assistant.\n"
        "If you received this, email is working correctly on the server.\n\n"
        "— Scheduling Assistant"
    )
    body_html = (
        "<html><body>"
        "<h2>🧪 Test Email</h2>"
        f"<p>Hello {user['email']},</p>"
        "<p>This is a test email from the Scheduling Assistant.</p>"
        "<p>If you received this, email is working correctly on the server.</p>"
        "<p>— Scheduling Assistant</p>"
        "</body></html>"
    )
    result = _send_email(user["email"], subject, body_text, body_html)
    logger.info("Test email result for %s: %s", user["email"], result)
    return result


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
