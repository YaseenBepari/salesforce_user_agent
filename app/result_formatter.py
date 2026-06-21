# =============================================================================
# Salesforce AI User Creation Agent — Result Formatter
# =============================================================================
"""
Formats and prints the final JSON result.

Determines the top-level status from sub-results and produces
both JSON and human-readable output.
"""

from __future__ import annotations

import json
import logging

from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax

from app.models import (
    FinalResult,
    ReferenceUser,
    UserCreationResult,
    PermissionCloneResult,
    TerritoryCloneResult,
)

logger = logging.getLogger("sf_agent")
console = Console()


def build_final_result(
    org_name: str,
    ref_user: ReferenceUser | None,
    creation_result: UserCreationResult | None,
    perm_result: PermissionCloneResult | None,
    terr_result: TerritoryCloneResult | None,
    screenshots: list[str],
    log_files: list[str],
    errors: list[str],
) -> dict:
    """
    Build the final result dictionary.

    Determines the overall status based on sub-results.
    """
    # Build reference user dict
    ref_dict = None
    if ref_user:
        ref_dict = {
            "id": ref_user.id,
            "username": ref_user.username,
            "profile": ref_user.profile_name,
            "role": ref_user.user_role_name,
        }

    # Build created user dict
    created_dict = None
    if creation_result and creation_result.created:
        created_dict = {
            "id": creation_result.id,
            "username": creation_result.username,
            "email": creation_result.email,
            "passwordResetEmailSent": creation_result.password_reset_email_sent,
        }

    # Build permission clone dict
    perm_dict = None
    if perm_result:
        perm_dict = {
            "status": perm_result.status,
            "totalFound": perm_result.total_found,
            "copied": perm_result.copied,
            "skipped": perm_result.skipped,
            "failed": perm_result.failed,
        }

    # Build territory clone dict
    terr_dict = None
    if terr_result:
        terr_dict = {
            "status": terr_result.status,
            "totalFound": terr_result.total_found,
            "copied": terr_result.copied,
            "skipped": terr_result.skipped,
            "failed": terr_result.failed,
        }

    # Determine overall status
    status = _determine_status(creation_result, perm_result, terr_result, errors)

    result = {
        "status": status,
        "selectedOrg": org_name,
        "referenceUser": ref_dict,
        "createdUser": created_dict,
        "permissionSetClone": perm_dict,
        "territoryClone": terr_dict,
        "screenshots": screenshots,
        "logs": log_files,
        "errors": errors,
    }

    return result


def _determine_status(
    creation_result: UserCreationResult | None,
    perm_result: PermissionCloneResult | None,
    terr_result: TerritoryCloneResult | None,
    errors: list[str],
) -> str:
    """Determine the top-level status string."""
    if errors:
        return "failed"

    if not creation_result or not creation_result.created:
        if creation_result and creation_result.error:
            return "failed"
        return "needs_human_action"

    # Check sub-results for warnings
    has_warnings = False
    if perm_result and perm_result.status in ("completed_with_warnings", "failed"):
        has_warnings = True
    if terr_result and terr_result.status in ("completed_with_warnings", "failed"):
        has_warnings = True

    if has_warnings:
        return "completed_with_warnings"

    return "success"


def print_result(result: dict) -> None:
    """Pretty-print the final result as JSON with Rich formatting."""
    json_str = json.dumps(result, indent=2, default=str)

    status = result.get("status", "unknown")
    if status == "success":
        color = "green"
        emoji = "✅"
    elif status == "completed_with_warnings":
        color = "yellow"
        emoji = "⚠️"
    elif status == "needs_human_action":
        color = "cyan"
        emoji = "🔵"
    else:
        color = "red"
        emoji = "❌"

    console.print()
    console.print(
        Panel(
            f"[bold {color}]{emoji} Final Result — {status.upper()}[/bold {color}]",
            border_style=color,
        )
    )
    console.print(
        Syntax(json_str, "json", theme="monokai", line_numbers=False)
    )
    console.print()

    # Also log the result
    logger.info("Final result: %s", json_str)
