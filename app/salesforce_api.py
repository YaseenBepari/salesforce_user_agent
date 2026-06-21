# =============================================================================
# Salesforce AI User Creation Agent — Salesforce REST API Client
# =============================================================================
"""
Core Salesforce REST API client.

Provides SOQL query execution, record creation, and user lookup.
All requests mask the Authorization header in logs.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

import requests

from app.salesforce_auth import SalesforceSession
from app.utils.mask_secrets import mask_headers
from app.utils.retry import sf_api_retry, SalesforceTransientError

logger = logging.getLogger("sf_agent")


class SalesforceAPIError(Exception):
    """Raised when a Salesforce API call fails."""

    def __init__(self, status_code: int, message: str, error_code: str = ""):
        self.status_code = status_code
        self.error_code = error_code
        super().__init__(f"Salesforce API error (HTTP {status_code}): {message}")


class SalesforceApiClient:
    """
    Salesforce REST API client.

    Parameters
    ----------
    session : SalesforceSession
        An authenticated session (access token + instance URL).
    api_version : str
        Salesforce API version (e.g. ``60.0``).
    """

    def __init__(self, session: SalesforceSession, api_version: str = "60.0"):
        self.session = session
        self.api_version = api_version
        self._base_url = f"{session.instance_url}/services/data/v{api_version}"
        self._http = requests.Session()
        self._http.headers.update(session.auth_header)
        self._http.headers.update({"Content-Type": "application/json"})

    # ------------------------------------------------------------------
    # SOQL Query
    # ------------------------------------------------------------------
    @sf_api_retry
    def run_soql_query(self, query: str) -> list[dict[str, Any]]:
        """
        Execute a SOQL query and return the list of records.

        Parameters
        ----------
        query : str
            A SOQL query string (should come from :mod:`app.soql_templates`).

        Returns
        -------
        list[dict]
            The ``records`` array from the query response.

        Raises
        ------
        SalesforceAPIError
            On non-2xx responses.
        SalesforceTransientError
            On retryable HTTP errors (429, 5xx).
        """
        url = f"{self._base_url}/query"
        params = {"q": query}

        logger.info("Executing SOQL query: %.200s...", query)
        logger.debug("Request headers: %s", mask_headers(dict(self._http.headers)))

        response = self._http.get(url, params=params, timeout=30)
        self._check_response(response, "SOQL query")

        data = response.json()
        records = data.get("records", [])
        logger.info("SOQL returned %d record(s).", len(records))
        return records

    # ------------------------------------------------------------------
    # Record Creation
    # ------------------------------------------------------------------
    @sf_api_retry
    def create_record(
        self, object_name: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        """
        Create a Salesforce record via POST.

        Parameters
        ----------
        object_name : str
            SObject name (e.g. ``PermissionSetAssignment``).
        payload : dict
            Field values for the new record.

        Returns
        -------
        dict
            The API response (includes ``id``, ``success``, ``errors``).

        Raises
        ------
        SalesforceAPIError
            On non-2xx responses.
        """
        url = f"{self._base_url}/sobjects/{object_name}"

        logger.info("Creating %s record...", object_name)
        logger.debug("Payload: %s", payload)

        response = self._http.post(url, json=payload, timeout=30)
        self._check_response(response, f"create {object_name}")

        data = response.json()
        logger.info(
            "%s created successfully — id: %s",
            object_name,
            data.get("id", "unknown"),
        )
        return data

    # ------------------------------------------------------------------
    # Convenience: find user by username
    # ------------------------------------------------------------------
    def find_user_by_username(self, username: str) -> Optional[dict[str, Any]]:
        """
        Find a Salesforce user by username.

        Returns the user record dict or ``None`` if not found.
        """
        from app.soql_templates import new_user_by_username

        records = self.run_soql_query(new_user_by_username(username))
        return records[0] if records else None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _check_response(self, response: requests.Response, context: str) -> None:
        """Raise appropriate errors for non-2xx responses."""
        if response.status_code in (429, 500, 502, 503, 504):
            raise SalesforceTransientError(
                response.status_code,
                f"{context}: {response.text[:300]}",
            )

        if not (200 <= response.status_code < 300):
            error_body = response.text[:500]
            error_code = ""
            try:
                errors = response.json()
                if isinstance(errors, list) and errors:
                    error_code = errors[0].get("errorCode", "")
                    error_body = errors[0].get("message", error_body)
            except Exception:
                pass
            raise SalesforceAPIError(
                response.status_code,
                f"{context}: {error_body}",
                error_code=error_code,
            )
