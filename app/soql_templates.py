# =============================================================================
# Salesforce AI User Creation Agent — SOQL Templates
# =============================================================================
"""
Predefined SOQL query templates.

All user input is escaped through :mod:`app.utils.safe_soql` before
interpolation.  No arbitrary SOQL is allowed.
"""

from __future__ import annotations

from app.utils.safe_soql import safe_soql_username, safe_soql_id


# ---------------------------------------------------------------------------
# User Queries
# ---------------------------------------------------------------------------

def reference_user_by_username(username: str) -> str:
    """
    SOQL to fetch the reference user's profile, role, and locale settings.

    Parameters
    ----------
    username : str
        Salesforce username (email-style, e.g. ``user@domain.com.sandbox``).

    Returns
    -------
    str
        A safe, escaped SOQL query string.
    """
    escaped = safe_soql_username(username)
    return (
        "SELECT Id, Username, FirstName, LastName, Email, "
        "ProfileId, Profile.Name, "
        "UserRoleId, UserRole.Name, "
        "UserType, TimeZoneSidKey, LocaleSidKey, "
        "LanguageLocaleKey, EmailEncodingKey, IsActive "
        f"FROM User WHERE Username = '{escaped}' LIMIT 1"
    )


def new_user_by_username(username: str) -> str:
    """
    SOQL to fetch a newly created user by username.

    Used after the user creation step to confirm success and retrieve the ID.
    """
    escaped = safe_soql_username(username)
    return (
        "SELECT Id, Username, FirstName, LastName, Email, "
        "ProfileId, Profile.Name, "
        "UserRoleId, UserRole.Name, IsActive "
        f"FROM User WHERE Username = '{escaped}' LIMIT 1"
    )


# ---------------------------------------------------------------------------
# Permission Set Queries
# ---------------------------------------------------------------------------

def permission_assignments_by_username(username: str) -> str:
    """
    SOQL to fetch Permission Set assignments for a user.

    Includes ``IsOwnedByProfile`` so that profile-owned sets can be filtered.
    """
    escaped = safe_soql_username(username)
    return (
        "SELECT AssigneeId, PermissionSetId, "
        "Assignee.Username, PermissionSet.Name, "
        "PermissionSet.Label, PermissionSet.IsOwnedByProfile "
        f"FROM PermissionSetAssignment "
        f"WHERE Assignee.Username IN ('{escaped}')"
    )


def existing_permission_assignments_by_user_id(user_id: str) -> str:
    """
    SOQL to fetch existing Permission Set assignments for a user by ID.

    Used to detect duplicates before cloning.
    """
    escaped = safe_soql_id(user_id)
    return (
        "SELECT AssigneeId, PermissionSetId, PermissionSet.Name "
        f"FROM PermissionSetAssignment "
        f"WHERE AssigneeId = '{escaped}'"
    )


# ---------------------------------------------------------------------------
# Territory Queries
# ---------------------------------------------------------------------------

def territory_assignments_by_username(username: str) -> str:
    """
    SOQL to fetch Territory assignments for a user.
    """
    escaped = safe_soql_username(username)
    return (
        "SELECT UserId, Territory2Id, Territory2.Name, User.Username "
        f"FROM UserTerritory2Association "
        f"WHERE User.Username IN ('{escaped}')"
    )


def existing_territories_by_user_id(user_id: str) -> str:
    """
    SOQL to fetch existing Territory assignments for a user by ID.

    Used to detect duplicates before cloning.
    """
    escaped = safe_soql_id(user_id)
    return (
        "SELECT UserId, Territory2Id, Territory2.Name "
        f"FROM UserTerritory2Association "
        f"WHERE UserId = '{escaped}'"
    )
