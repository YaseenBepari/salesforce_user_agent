# =============================================================================
# Salesforce AI User Creation Agent — Safe SOQL Utilities
# =============================================================================
"""
Functions to safely escape and validate values before they are interpolated
into SOQL query templates.

Rules:
  1. Trim whitespace.
  2. Validate username format (email-style).
  3. Escape single quotes.
  4. Reject suspicious SOQL injection fragments.
  5. Never allow arbitrary SOQL from user input.
"""

from __future__ import annotations

import re


class SOQLInjectionError(Exception):
    """Raised when input contains suspicious SOQL fragments."""


class InvalidUsernameError(Exception):
    """Raised when a username does not match expected format."""


# ---------------------------------------------------------------------------
# Suspicious fragments that should never appear in interpolated values
# ---------------------------------------------------------------------------
_SUSPICIOUS_PATTERNS: list[re.Pattern] = [
    re.compile(r"\bOR\b", re.IGNORECASE),
    re.compile(r"\bAND\b", re.IGNORECASE),
    re.compile(r"\bSELECT\b", re.IGNORECASE),
    re.compile(r"\bINSERT\b", re.IGNORECASE),
    re.compile(r"\bUPDATE\b", re.IGNORECASE),
    re.compile(r"\bDELETE\b", re.IGNORECASE),
    re.compile(r"\bDROP\b", re.IGNORECASE),
    re.compile(r"\bUNION\b", re.IGNORECASE),
    re.compile(r"--"),           # SQL comment
    re.compile(r"/\*"),          # block comment start
    re.compile(r"\*/"),          # block comment end
    re.compile(r";"),            # statement terminator
]

# Salesforce usernames look like email addresses, possibly with .sandbox
_USERNAME_PATTERN = re.compile(
    r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}(\.[a-zA-Z0-9]+)*$"
)


def escape_soql_string(value: str) -> str:
    """
    Escape a string value for safe interpolation into a SOQL query.

    - Trims leading/trailing whitespace.
    - Rejects empty strings.
    - Escapes single quotes (``'`` → ``\\'``).
    - Escapes backslashes (``\\`` → ``\\\\``).
    - Rejects suspicious SOQL fragments.

    Returns the escaped string (without surrounding quotes — the caller
    must wrap it in single quotes in the SOQL template).
    """
    value = value.strip()
    if not value:
        raise ValueError("SOQL value must not be empty.")

    reject_suspicious_fragments(value)

    # Escape backslashes first, then single quotes
    value = value.replace("\\", "\\\\")
    value = value.replace("'", "\\'")
    return value


def validate_username_format(username: str) -> str:
    """
    Validate that *username* looks like a Salesforce username (email-style).

    Returns the trimmed username on success.
    Raises :class:`InvalidUsernameError` on failure.
    """
    username = username.strip()
    if not _USERNAME_PATTERN.match(username):
        raise InvalidUsernameError(
            f"Username '{username}' does not match expected "
            f"Salesforce email-style format (e.g. user@domain.com)."
        )
    return username


def reject_suspicious_fragments(value: str) -> None:
    """
    Raise :class:`SOQLInjectionError` if *value* contains patterns
    commonly associated with SOQL injection.
    """
    for pattern in _SUSPICIOUS_PATTERNS:
        if pattern.search(value):
            raise SOQLInjectionError(
                f"Input contains suspicious SOQL fragment matching "
                f"pattern '{pattern.pattern}': '{value}'"
            )


def safe_soql_username(username: str) -> str:
    """
    Validate and escape a Salesforce username for SOQL interpolation.

    This is the preferred entry point for all username-based queries.
    """
    validated = validate_username_format(username)
    return escape_soql_string(validated)


def safe_soql_id(sf_id: str) -> str:
    """
    Validate and escape a Salesforce ID for SOQL interpolation.

    Salesforce IDs are 15 or 18 alphanumeric characters.
    """
    sf_id = sf_id.strip()
    if not re.match(r"^[a-zA-Z0-9]{15,18}$", sf_id):
        raise ValueError(f"Invalid Salesforce ID format: '{sf_id}'")
    return escape_soql_string(sf_id)
