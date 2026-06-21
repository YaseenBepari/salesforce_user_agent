# =============================================================================
# Salesforce AI User Creation Agent — Pydantic Models
# =============================================================================
"""
Data models for the entire application.

Every structured input, output, and intermediate result is modelled here
so that validation is automatic and serialisation is trivial.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Org Configuration
# ---------------------------------------------------------------------------
class OrgConfig(BaseModel):
    """A single Salesforce org's connection details."""

    name: str = Field(..., description="Display name, e.g. BSTEST1")
    login_url: str = Field(..., description="Salesforce login URL")
    allowed_domain: str = Field(..., description="Domain marker for validation")
    username: str = Field(default="", description="Env-sourced SF username")
    password: str = Field(default="", description="Env-sourced SF password")
    security_token: str = Field(default="", description="Env-sourced SF security token")


# ---------------------------------------------------------------------------
# Reference User (fetched from Salesforce)
# ---------------------------------------------------------------------------
class ReferenceUser(BaseModel):
    """The existing Salesforce user whose settings will be cloned."""

    id: str = Field(..., description="Salesforce User ID (18-char)")
    username: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[str] = None
    profile_id: Optional[str] = None
    profile_name: Optional[str] = None
    user_role_id: Optional[str] = None
    user_role_name: Optional[str] = None
    user_type: Optional[str] = None
    time_zone_sid_key: Optional[str] = None
    locale_sid_key: Optional[str] = None
    language_locale_key: Optional[str] = None
    email_encoding_key: Optional[str] = None
    is_active: bool = True


# ---------------------------------------------------------------------------
# New User Input (from CLI)
# ---------------------------------------------------------------------------
class NewUserInput(BaseModel):
    """User-provided details for the new Salesforce user."""

    first_name: str = Field(..., min_length=1)
    last_name: str = Field(..., min_length=1)
    email: str
    username: str
    alias: str = Field(..., max_length=8)
    community_nickname: Optional[str] = None
    active: bool = True

    # Cloned from reference user (filled after ref user query)
    profile_name: Optional[str] = None
    role_name: Optional[str] = None
    time_zone_sid_key: Optional[str] = None
    locale_sid_key: Optional[str] = None
    language_locale_key: Optional[str] = None
    email_encoding_key: Optional[str] = None


# ---------------------------------------------------------------------------
# User Creation Result
# ---------------------------------------------------------------------------
class UserCreationResult(BaseModel):
    """Outcome of the Salesforce user creation step."""

    id: Optional[str] = None
    username: Optional[str] = None
    email: Optional[str] = None
    password_reset_email_sent: bool = False
    created: bool = False
    error: Optional[str] = None


# ---------------------------------------------------------------------------
# Permission Set Cloning
# ---------------------------------------------------------------------------
class PermissionSetEntry(BaseModel):
    """A single Permission Set assignment record."""

    permission_set_id: str
    permission_set_name: str
    permission_set_label: Optional[str] = None
    is_owned_by_profile: bool = False


class PermissionCloneResult(BaseModel):
    """Outcome of Permission Set cloning."""

    status: str = Field(
        default="skipped",
        description="completed | skipped | completed_with_warnings | failed",
    )
    total_found: int = 0
    copied: list[str] = Field(default_factory=list)
    skipped: list[dict] = Field(default_factory=list)
    failed: list[dict] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Territory Cloning
# ---------------------------------------------------------------------------
class TerritoryEntry(BaseModel):
    """A single Territory assignment record."""

    territory2_id: str
    territory_name: str


class TerritoryCloneResult(BaseModel):
    """Outcome of Territory cloning."""

    status: str = Field(
        default="skipped",
        description="completed | skipped | completed_with_warnings | failed",
    )
    total_found: int = 0
    copied: list[str] = Field(default_factory=list)
    skipped: list[dict] = Field(default_factory=list)
    failed: list[dict] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Final Result
# ---------------------------------------------------------------------------
class FinalResult(BaseModel):
    """Top-level result returned at the end of the workflow."""

    status: str = Field(
        default="failed",
        description="success | failed | needs_human_action | completed_with_warnings",
    )
    selected_org: Optional[str] = None
    reference_user: Optional[dict] = None
    created_user: Optional[dict] = None
    permission_set_clone: Optional[dict] = None
    territory_clone: Optional[dict] = None
    screenshots: list[str] = Field(default_factory=list)
    logs: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
