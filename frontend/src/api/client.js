/**
 * API client for communicating with the FastAPI backend.
 * Base URL is read from VITE_API_URL env var.
 * Auth token is stored in localStorage and sent as Bearer header.
 */

const BASE_URL = import.meta.env.VITE_API_URL || "";

// ---------------------------------------------------------------------------
// Token management
// ---------------------------------------------------------------------------

const TOKEN_KEY = "scheduling_assistant_token";
const EMAIL_KEY = "scheduling_assistant_email";

export function getToken() {
    return localStorage.getItem(TOKEN_KEY);
}

export function getEmail() {
    return localStorage.getItem(EMAIL_KEY);
}

export function setAuth(token, email) {
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(EMAIL_KEY, email);
}

export function clearAuth() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(EMAIL_KEY);
}

export function isAuthenticated() {
    return !!getToken();
}

/**
 * Build headers with auth token.
 */
function authHeaders(extra = {}) {
    const token = getToken();
    const headers = { "Content-Type": "application/json", ...extra };
    if (token) {
        headers["Authorization"] = `Bearer ${token}`;
    }
    return headers;
}

// ---------------------------------------------------------------------------
// Auth API
// ---------------------------------------------------------------------------

/**
 * Register a new user account.
 * @param {string} email
 * @param {string} password
 * @returns {Promise<Object>} - { token, email }
 */
export async function register(email, password) {
    const response = await fetch(`${BASE_URL}/api/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
    });

    const data = await response.json();

    if (!response.ok) {
        throw new Error(data.detail || "Registration failed.");
    }

    setAuth(data.token, data.email);
    return data;
}

/**
 * Login an existing user.
 * @param {string} email
 * @param {string} password
 * @returns {Promise<Object>} - { token, email }
 */
export async function login(email, password) {
    const response = await fetch(`${BASE_URL}/api/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
    });

    const data = await response.json();

    if (!response.ok) {
        throw new Error(data.detail || "Login failed.");
    }

    setAuth(data.token, data.email);
    return data;
}

/**
 * Logout the current user.
 */
export async function logout() {
    try {
        await fetch(`${BASE_URL}/api/logout`, {
            method: "POST",
            headers: authHeaders(),
        });
    } catch (e) {
        // Ignore errors on logout
    }
    clearAuth();
}

// ---------------------------------------------------------------------------
// Chat API (authenticated)
// ---------------------------------------------------------------------------

/**
 * Send a chat message to the backend.
 * @param {string} threadId - Conversation thread ID
 * @param {string} message - User message
 * @param {string|null} webhookUrl - Optional user-provided webhook URL
 * @returns {Promise<Object>} - { thread_id, reply, pending_booking }
 */
export async function sendMessage(threadId, message, webhookUrl) {
    const response = await fetch(`${BASE_URL}/api/chat`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({
            thread_id: threadId,
            message: message,
            webhook_url: webhookUrl || null,
        }),
    });

    if (response.status === 401) {
        clearAuth();
        throw new Error("Session expired. Please login again.");
    }

    if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.detail || `Chat request failed: ${response.status}`);
    }

    return response.json();
}

/**
 * Retrieve conversation history for a thread.
 * @param {string} threadId - Conversation thread ID
 * @returns {Promise<Object>} - { thread_id, messages }
 */
export async function getHistory(threadId) {
    const response = await fetch(`${BASE_URL}/api/history/${threadId}`, {
        headers: authHeaders(),
    });

    if (response.status === 401) {
        clearAuth();
        throw new Error("Session expired. Please login again.");
    }

    if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.detail || `History request failed: ${response.status}`);
    }

    return response.json();
}

/**
 * Create a new conversation thread.
 * @returns {Promise<Object>} - { thread_id }
 */
export async function createThread() {
    const response = await fetch(`${BASE_URL}/api/thread`, {
        method: "POST",
        headers: authHeaders(),
    });

    if (response.status === 401) {
        clearAuth();
        throw new Error("Session expired. Please login again.");
    }

    if (!response.ok) {
        throw new Error(`Thread creation failed: ${response.status}`);
    }

    return response.json();
}

/**
 * List all conversation threads for the authenticated user.
 * @returns {Promise<Object>} - { email, threads }
 */
export async function getUserThreads() {
    const response = await fetch(`${BASE_URL}/api/threads`, {
        headers: authHeaders(),
    });

    if (response.status === 401) {
        clearAuth();
        throw new Error("Session expired. Please login again.");
    }

    if (!response.ok) {
        throw new Error(`Failed to list threads: ${response.status}`);
    }

    return response.json();
}

/**
 * Test a webhook URL by sending a test payload.
 * @param {string} webhookUrl - The webhook URL to test
 * @returns {Promise<Object>} - { success, message }
 */
export async function testWebhook(webhookUrl) {
    const response = await fetch(`${BASE_URL}/api/test-webhook`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({ webhook_url: webhookUrl }),
    });

    if (response.status === 401) {
        clearAuth();
        throw new Error("Session expired. Please login again.");
    }

    if (!response.ok) {
        throw new Error(`Webhook test failed: ${response.status}`);
    }

    return response.json();
}
