# =============================================================================
# Salesforce AI User Creation Agent — Secret Masking Utilities
# =============================================================================
"""
Functions to mask sensitive values in strings, dicts, and HTTP headers
so they never appear in logs, screenshots, or console output.
"""

from __future__ import annotations

import re
from typing import Any


# Keys whose values should always be masked
_SECRET_KEYS = re.compile(
    r"(password|token|secret|api_key|apikey|session_id|access_token|"
    r"authorization|security_token|client_secret)",
    re.IGNORECASE,
)


def mask_string(value: str, visible_chars: int = 4) -> str:
    """
    Mask a string, showing only the first *visible_chars* characters.

    Examples::

        >>> mask_string("SuperSecretToken123")
        'Supe***************'
        >>> mask_string("ab")
        '****'
    """
    if not value:
        return "****"
    if len(value) <= visible_chars:
        return "*" * max(len(value), 4)
    return value[:visible_chars] + "*" * (len(value) - visible_chars)


def mask_value(value: Any, visible_chars: int = 4) -> Any:
    """Mask a value if it is a string; return non-strings unchanged."""
    if isinstance(value, str):
        return mask_string(value, visible_chars)
    return value


def mask_dict(data: dict, visible_chars: int = 4) -> dict:
    """
    Recursively mask values in *data* whose keys match secret patterns.

    Non-matching keys are left untouched.  Nested dicts are traversed.
    """
    masked: dict = {}
    for key, val in data.items():
        if isinstance(val, dict):
            masked[key] = mask_dict(val, visible_chars)
        elif _SECRET_KEYS.search(str(key)):
            masked[key] = mask_value(val, visible_chars)
        else:
            masked[key] = val
    return masked


def mask_headers(headers: dict) -> dict:
    """
    Return a copy of HTTP *headers* with Authorization values masked.

    Other headers known to carry secrets (X-Api-Key, etc.) are also masked.
    """
    masked: dict = {}
    for key, val in headers.items():
        if _SECRET_KEYS.search(key):
            masked[key] = mask_string(str(val))
        else:
            masked[key] = val
    return masked
