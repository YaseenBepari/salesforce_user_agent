# =============================================================================
# Salesforce AI User Creation Agent — Retry Helpers
# =============================================================================
"""
Reusable retry decorators built on ``tenacity``.

Two decorators are provided:
- ``sf_api_retry`` — for Salesforce REST API calls (retries on transient HTTP errors).
- ``playwright_retry`` — for Playwright UI actions (retries on timeout).
"""

import logging

from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
    before_sleep_log,
)
from requests.exceptions import ConnectionError, Timeout
from playwright.sync_api import TimeoutError as PlaywrightTimeout

logger = logging.getLogger("sf_agent")


class SalesforceTransientError(Exception):
    """Raised when Salesforce returns a retryable HTTP status (429, 5xx)."""

    def __init__(self, status_code: int, message: str = ""):
        self.status_code = status_code
        super().__init__(f"HTTP {status_code}: {message}")


# ---------------------------------------------------------------------------
# Salesforce API retry decorator
# ---------------------------------------------------------------------------
sf_api_retry = retry(
    retry=retry_if_exception_type((SalesforceTransientError, ConnectionError, Timeout)),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    before_sleep=before_sleep_log(logger, logging.WARNING),
    reraise=True,
)

# ---------------------------------------------------------------------------
# Playwright UI retry decorator
# ---------------------------------------------------------------------------
playwright_retry = retry(
    retry=retry_if_exception_type(PlaywrightTimeout),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=15),
    before_sleep=before_sleep_log(logger, logging.WARNING),
    reraise=True,
)
