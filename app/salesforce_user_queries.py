# =============================================================================
# Salesforce AI User Creation Agent — User Query Helpers
# =============================================================================
"""
Higher-level Salesforce user query functions.

These translate raw SOQL records into typed :mod:`app.models` objects
and handle edge cases (user not found, inactive user, etc.).
"""

from __future__ import annotations

import logging
from typing import Optional

from app.models import ReferenceUser
from app.salesforce_api import SalesforceApiClient
from app.soql_templates import (
    reference_user_by_username,
    new_user_by_username,
)

logger = logging.getLogger("sf_agent")


def get_reference_user(
    api_client: SalesforceApiClient, username: str
) -> Optional[ReferenceUser]:
    """
    Query Salesforce for the reference user and return a typed model.

    Returns ``None`` if the user is not found.
    """
    query = reference_user_by_username(username)
    records = api_client.run_soql_query(query)

    if not records:
        logger.warning("Reference user '%s' not found.", username)
        return None

    rec = records[0]
    ref_user = ReferenceUser(
        id=rec["Id"],
        username=rec["Username"],
        first_name=rec.get("FirstName"),
        last_name=rec.get("LastName"),
        email=rec.get("Email"),
        profile_id=rec.get("ProfileId"),
        profile_name=_nested(rec, "Profile", "Name"),
        user_role_id=rec.get("UserRoleId"),
        user_role_name=_nested(rec, "UserRole", "Name"),
        user_type=rec.get("UserType"),
        time_zone_sid_key=rec.get("TimeZoneSidKey"),
        locale_sid_key=rec.get("LocaleSidKey"),
        language_locale_key=rec.get("LanguageLocaleKey"),
        email_encoding_key=rec.get("EmailEncodingKey"),
        is_active=rec.get("IsActive", True),
    )

    logger.info(
        "Reference user found: %s (Profile: %s, Role: %s, Active: %s)",
        ref_user.username,
        ref_user.profile_name,
        ref_user.user_role_name or "<none>",
        ref_user.is_active,
    )
    return ref_user


def get_new_user(
    api_client: SalesforceApiClient, username: str
) -> Optional[dict]:
    """
    Query Salesforce for a newly created user by username.

    Returns the raw record dict or ``None``.
    """
    query = new_user_by_username(username)
    records = api_client.run_soql_query(query)

    if not records:
        logger.warning("New user '%s' not found after creation.", username)
        return None

    rec = records[0]
    logger.info("New user confirmed: Id=%s, Username=%s", rec["Id"], rec["Username"])
    return rec


def check_username_exists(
    api_client: SalesforceApiClient, username: str
) -> bool:
    """Return True if a user with the given username already exists."""
    result = api_client.find_user_by_username(username)
    exists = result is not None
    if exists:
        logger.warning("Username '%s' already exists in Salesforce.", username)
    return exists


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _nested(record: dict, parent_key: str, child_key: str) -> Optional[str]:
    """Safely extract a nested value like ``record['Profile']['Name']``."""
    parent = record.get(parent_key)
    if isinstance(parent, dict):
        return parent.get(child_key)
    return None
