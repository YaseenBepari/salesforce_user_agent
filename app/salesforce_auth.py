# =============================================================================
# Salesforce AI User Creation Agent — Salesforce Authentication
# =============================================================================
"""
Handles Salesforce REST API authentication via the OAuth2
Username-Password flow.

The access token is stored **only in memory** and never logged.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

import requests

from app.models import OrgConfig
from app.utils.mask_secrets import mask_headers

logger = logging.getLogger("sf_agent")


class SalesforceAuthError(Exception):
    """Raised when Salesforce authentication fails."""


@dataclass
class SalesforceSession:
    """Holds the authenticated session details (in memory only)."""

    access_token: str
    instance_url: str
    token_type: str = "Bearer"
    issued_at: Optional[str] = None

    @property
    def auth_header(self) -> dict[str, str]:
        """Return the Authorization header dict."""
        return {"Authorization": f"{self.token_type} {self.access_token}"}


def authenticate(org_config: OrgConfig, api_version: str = "60.0") -> SalesforceSession:
    """
    Authenticate to Salesforce using the OAuth2 Username-Password flow.

    Parameters
    ----------
    org_config : OrgConfig
        The selected org's configuration (login URL, username, password, token).
    api_version : str
        Salesforce API version (used for logging only here).

    Returns
    -------
    SalesforceSession
        An authenticated session with access token and instance URL.

    Raises
    ------
    SalesforceAuthError
        If authentication fails.
    """
    token_url = f"{org_config.login_url}/services/oauth2/token"

    # Build the password — Salesforce expects password + security_token concatenated
    password = org_config.password
    if org_config.security_token:
        password += org_config.security_token

    payload = {
        "grant_type": "password",
        "client_id": "3MVG9CEn_O3jvv0wznHMkE4CVZKgcuzQafkLGxlDl0MvqvKZk3rL6VQjqmrr_7Xl.9ZAKmMYO6kXM0Vaz_CjL",
        "client_secret": "YOUR_CLIENT_SECRET",  # Replace with your Connected App secret
        "username": org_config.username,
        "password": password,
    }

    logger.info(
        "Authenticating to Salesforce org '%s' at %s",
        org_config.name,
        org_config.login_url,
    )

    try:
        response = requests.post(token_url, data=payload, timeout=30)
    except requests.exceptions.RequestException as exc:
        raise SalesforceAuthError(
            f"Network error during Salesforce authentication: {exc}"
        ) from exc

    if response.status_code != 200:
        error_body = response.text[:500]
        logger.error(
            "Salesforce auth failed (HTTP %d): %s",
            response.status_code,
            error_body,
        )
        raise SalesforceAuthError(
            f"Salesforce authentication failed (HTTP {response.status_code}): {error_body}"
        )

    data = response.json()
    session = SalesforceSession(
        access_token=data["access_token"],
        instance_url=data["instance_url"],
        token_type=data.get("token_type", "Bearer"),
        issued_at=data.get("issued_at"),
    )

    logger.info(
        "Authenticated successfully — instance: %s",
        session.instance_url,
    )
    return session


def authenticate_with_session_id(
    instance_url: str, session_id: str
) -> SalesforceSession:
    """
    Create a SalesforceSession from a pre-existing session ID.

    This is useful when the browser login (Playwright) has already
    established a session and we can extract the session cookie.

    Parameters
    ----------
    instance_url : str
        The Salesforce instance URL (e.g. ``https://myorg.my.salesforce.com``).
    session_id : str
        The Salesforce session ID / access token.

    Returns
    -------
    SalesforceSession
    """
    return SalesforceSession(
        access_token=session_id,
        instance_url=instance_url.rstrip("/"),
    )
