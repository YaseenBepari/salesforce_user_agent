# =============================================================================
# Salesforce AI User Creation Agent — Claude API Client
# =============================================================================
"""
HTTP client for a Claude-compatible Messages API.

Supports custom gateway endpoints (``CLAUDE_BASE_URL``) and model
overrides (``CLAUDE_MODEL``).  The actual API key is loaded from
environment variables and never hardcoded.
"""

from __future__ import annotations

import logging
from typing import Optional

import requests
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from app.utils.mask_secrets import mask_headers

logger = logging.getLogger("sf_agent")


class ClaudeAPIError(Exception):
    """Raised when the Claude API returns an error."""

    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        super().__init__(f"Claude API error (HTTP {status_code}): {message}")


class ClaudeClient:
    """
    Minimal client for the Anthropic Messages API (or compatible gateway).

    Parameters
    ----------
    api_key : str
        API key (from ``CLAUDE_API_KEY`` env var).
    base_url : str
        Base URL of the API gateway.
    model : str
        Model identifier (e.g. ``claude-opus-4-7``).
    """

    def __init__(self, api_key: str, base_url: str, model: str):
        if not api_key:
            logger.warning("Claude API key is not configured — AI features will be skipped.")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._session = requests.Session()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    @retry(
        retry=retry_if_exception_type(requests.exceptions.ConnectionError),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=15),
        reraise=True,
    )
    def send_message(
        self,
        system_prompt: str,
        user_message: str,
        max_tokens: int = 2048,
        temperature: float = 0.3,
    ) -> str:
        """
        Send a message to the Claude API and return the assistant text.

        Parameters
        ----------
        system_prompt : str
            System-level instructions.
        user_message : str
            The user-side message.
        max_tokens : int
            Maximum tokens in the response.
        temperature : float
            Sampling temperature.

        Returns
        -------
        str
            The assistant's text response.

        Raises
        ------
        ClaudeAPIError
            On non-2xx responses.
        """
        if not self.api_key:
            return "[Claude AI is not configured — skipping AI analysis]"

        url = f"{self.base_url}/messages"
        headers = {
            "Content-Type": "application/json",
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
        }
        payload = {
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "system": system_prompt,
            "messages": [
                {"role": "user", "content": user_message},
            ],
        }

        logger.debug("Claude API request to %s (headers: %s)", url, mask_headers(headers))

        response = self._session.post(url, json=payload, headers=headers, timeout=120)

        if response.status_code != 200:
            error_text = response.text[:500]
            logger.error("Claude API error: HTTP %d — %s", response.status_code, error_text)
            raise ClaudeAPIError(response.status_code, error_text)

        data = response.json()
        # Extract text from the first content block
        content_blocks = data.get("content", [])
        if content_blocks:
            return content_blocks[0].get("text", "")
        return ""

    def is_configured(self) -> bool:
        """Return True if the Claude API key is set."""
        return bool(self.api_key)
