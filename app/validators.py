# =============================================================================
# Salesforce AI User Creation Agent — Input Validators
# =============================================================================
"""
Validation functions for user input.

All validators raise ``ValueError`` with a descriptive message on failure.
"""

from __future__ import annotations

import re
from typing import Optional

from app.models import NewUserInput, OrgConfig


# ---------------------------------------------------------------------------
# Email validation
# ---------------------------------------------------------------------------
_EMAIL_PATTERN = re.compile(
    r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$"
)


def validate_email(email: str) -> str:
    """
    Validate that *email* has a valid format.

    Returns the trimmed email.
    Raises ``ValueError`` if invalid.
    """
    email = email.strip()
    if not _EMAIL_PATTERN.match(email):
        raise ValueError(f"Invalid email format: '{email}'")
    return email


# ---------------------------------------------------------------------------
# Salesforce username validation
# ---------------------------------------------------------------------------
_SF_USERNAME_PATTERN = re.compile(
    r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}(\.[a-zA-Z0-9]+)*$"
)


def validate_sf_username(username: str) -> str:
    """
    Validate that *username* is a Salesforce-style username.

    Salesforce usernames look like email addresses and may have
    additional suffixes (e.g. ``.sandbox``).

    Returns the trimmed username.
    """
    username = username.strip()
    if not _SF_USERNAME_PATTERN.match(username):
        raise ValueError(
            f"Invalid Salesforce username format: '{username}'. "
            f"Expected email-style (e.g. user@domain.com or user@domain.com.sandbox)."
        )
    return username


# ---------------------------------------------------------------------------
# Alias validation
# ---------------------------------------------------------------------------

def validate_alias(alias: str) -> str:
    """
    Validate that *alias* is at most 8 characters.

    Returns the trimmed alias.
    """
    alias = alias.strip()
    if not alias:
        raise ValueError("Alias must not be empty.")
    if len(alias) > 8:
        raise ValueError(
            f"Alias '{alias}' is too long ({len(alias)} chars). "
            f"Maximum is 8 characters."
        )
    return alias


# ---------------------------------------------------------------------------
# Org selection validation
# ---------------------------------------------------------------------------

def validate_org_selection(
    org_name: str, available_orgs: list[OrgConfig]
) -> OrgConfig:
    """
    Validate that *org_name* matches one of the configured orgs.

    Returns the matching :class:`OrgConfig`.
    """
    for org in available_orgs:
        if org.name.upper() == org_name.upper():
            return org
    available = [o.name for o in available_orgs]
    raise ValueError(
        f"Unknown org '{org_name}'. Available orgs: {available}"
    )


# ---------------------------------------------------------------------------
# Required fields validation
# ---------------------------------------------------------------------------

def validate_required_fields(new_user: NewUserInput) -> list[str]:
    """
    Validate that all required fields are present and valid.

    Returns a list of validation error messages (empty = valid).
    """
    errors: list[str] = []

    if not new_user.first_name.strip():
        errors.append("First name is required.")
    if not new_user.last_name.strip():
        errors.append("Last name is required.")

    try:
        validate_email(new_user.email)
    except ValueError as exc:
        errors.append(str(exc))

    try:
        validate_sf_username(new_user.username)
    except ValueError as exc:
        errors.append(str(exc))

    try:
        validate_alias(new_user.alias)
    except ValueError as exc:
        errors.append(str(exc))

    return errors


def validate_all_inputs(
    org: OrgConfig,
    ref_username: str,
    new_user: NewUserInput,
    available_orgs: list[OrgConfig],
) -> list[str]:
    """
    Run all input validations.

    Returns a list of error messages (empty = all valid).
    """
    errors: list[str] = []

    # Validate org
    try:
        validate_org_selection(org.name, available_orgs)
    except ValueError as exc:
        errors.append(str(exc))

    # Validate reference username
    try:
        validate_sf_username(ref_username)
    except ValueError as exc:
        errors.append(f"Reference username: {exc}")

    # Validate new user fields
    field_errors = validate_required_fields(new_user)
    errors.extend(field_errors)

    return errors
