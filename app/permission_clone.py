# =============================================================================
# Salesforce AI User Creation Agent — Permission Set Cloning
# =============================================================================
"""
Clone Permission Set assignments from a reference user to a new user.

Logic:
  1. Query reference user's Permission Set assignments.
  2. Filter out profile-owned sets (IsOwnedByProfile = true).
  3. Query existing assignments for the new user (avoid duplicates).
  4. Create missing assignments via REST API.
  5. Continue on individual failures — never abort the whole batch.
  6. Return a detailed result with copied/skipped/failed.
"""

from __future__ import annotations

import logging
from typing import Any

from app.models import PermissionCloneResult, PermissionSetEntry
from app.salesforce_api import SalesforceApiClient, SalesforceAPIError
from app.soql_templates import (
    permission_assignments_by_username,
    existing_permission_assignments_by_user_id,
)

logger = logging.getLogger("sf_agent")


def get_reference_permission_sets(
    api_client: SalesforceApiClient, username: str
) -> list[PermissionSetEntry]:
    """
    Fetch Permission Set assignments for the reference user.

    Returns a list of :class:`PermissionSetEntry` objects.
    """
    query = permission_assignments_by_username(username)
    records = api_client.run_soql_query(query)

    entries = []
    for rec in records:
        ps = rec.get("PermissionSet", {}) or {}
        entries.append(
            PermissionSetEntry(
                permission_set_id=rec["PermissionSetId"],
                permission_set_name=ps.get("Name", "Unknown"),
                permission_set_label=ps.get("Label"),
                is_owned_by_profile=ps.get("IsOwnedByProfile", False),
            )
        )

    logger.info(
        "Reference user has %d Permission Set assignment(s).", len(entries)
    )
    return entries


def get_new_user_existing_permission_sets(
    api_client: SalesforceApiClient, user_id: str
) -> set[str]:
    """
    Fetch existing Permission Set IDs already assigned to the new user.

    Returns a set of Permission Set IDs.
    """
    query = existing_permission_assignments_by_user_id(user_id)
    records = api_client.run_soql_query(query)
    existing = {rec["PermissionSetId"] for rec in records}
    logger.info("New user has %d existing Permission Set assignment(s).", len(existing))
    return existing


def filter_permission_sets(
    ref_sets: list[PermissionSetEntry],
    existing_ids: set[str],
) -> tuple[list[PermissionSetEntry], list[dict]]:
    """
    Filter Permission Sets:
      - Remove profile-owned sets.
      - Remove sets already assigned to the new user.

    Returns
    -------
    tuple[list[PermissionSetEntry], list[dict]]
        (sets_to_clone, skipped_entries_with_reasons)
    """
    to_clone: list[PermissionSetEntry] = []
    skipped: list[dict] = []

    for ps in ref_sets:
        if ps.is_owned_by_profile:
            skipped.append({
                "name": ps.permission_set_name,
                "reason": "PermissionSet.IsOwnedByProfile=true",
            })
            logger.info(
                "Skipping '%s' — owned by profile.", ps.permission_set_name
            )
        elif ps.permission_set_id in existing_ids:
            skipped.append({
                "name": ps.permission_set_name,
                "reason": "Already assigned to new user",
            })
            logger.info(
                "Skipping '%s' — already assigned.", ps.permission_set_name
            )
        else:
            to_clone.append(ps)

    logger.info(
        "Permission Sets to clone: %d, skipped: %d",
        len(to_clone),
        len(skipped),
    )
    return to_clone, skipped


def clone_permission_sets(
    api_client: SalesforceApiClient,
    new_user_id: str,
    sets_to_clone: list[PermissionSetEntry],
) -> PermissionCloneResult:
    """
    Create Permission Set assignments for the new user.

    If an individual assignment fails, log the error and continue
    with the remaining assignments.

    Parameters
    ----------
    api_client : SalesforceApiClient
        Authenticated API client.
    new_user_id : str
        The Salesforce ID of the new user.
    sets_to_clone : list[PermissionSetEntry]
        Filtered Permission Sets to assign.

    Returns
    -------
    PermissionCloneResult
        Detailed result with copied, skipped, and failed lists.
    """
    copied: list[str] = []
    failed: list[dict] = []

    for ps in sets_to_clone:
        payload = {
            "AssigneeId": new_user_id,
            "PermissionSetId": ps.permission_set_id,
        }

        try:
            logger.info(
                "Assigning Permission Set '%s' (ID: %s) to user %s...",
                ps.permission_set_name,
                ps.permission_set_id,
                new_user_id,
            )
            result = api_client.create_record("PermissionSetAssignment", payload)
            if result.get("success") or result.get("id"):
                copied.append(ps.permission_set_name)
                logger.info("✓ Assigned '%s'.", ps.permission_set_name)
            else:
                error_msg = str(result.get("errors", "Unknown error"))
                failed.append({
                    "name": ps.permission_set_name,
                    "reason": error_msg,
                })
                logger.error("✗ Failed to assign '%s': %s", ps.permission_set_name, error_msg)
        except SalesforceAPIError as exc:
            failed.append({
                "name": ps.permission_set_name,
                "reason": str(exc),
            })
            logger.error(
                "✗ Failed to assign '%s': %s",
                ps.permission_set_name,
                exc,
            )
        except Exception as exc:
            failed.append({
                "name": ps.permission_set_name,
                "reason": f"Unexpected error: {exc}",
            })
            logger.error(
                "✗ Unexpected error assigning '%s': %s",
                ps.permission_set_name,
                exc,
            )

    # Determine status
    if not copied and not failed:
        status = "skipped"
    elif failed and not copied:
        status = "failed"
    elif failed:
        status = "completed_with_warnings"
    else:
        status = "completed"

    return PermissionCloneResult(
        status=status,
        total_found=len(sets_to_clone),
        copied=copied,
        failed=failed,
    )


def run_permission_clone(
    api_client: SalesforceApiClient,
    ref_username: str,
    new_user_id: str,
    dry_run: bool = False,
    skipped_by_approval: bool = False,
) -> PermissionCloneResult:
    """
    Full Permission Set cloning workflow.

    Parameters
    ----------
    api_client : SalesforceApiClient
    ref_username : str
        Reference user's username.
    new_user_id : str
        New user's Salesforce ID.
    dry_run : bool
        If True, do not create assignments.
    skipped_by_approval : bool
        If True, the human rejected approval.

    Returns
    -------
    PermissionCloneResult
    """
    # 1. Fetch reference sets
    ref_sets = get_reference_permission_sets(api_client, ref_username)

    if not ref_sets:
        logger.info("No Permission Set assignments found for reference user.")
        return PermissionCloneResult(status="skipped", total_found=0)

    # 2. Fetch existing sets for new user
    existing_ids = get_new_user_existing_permission_sets(api_client, new_user_id)

    # 3. Filter
    to_clone, skipped = filter_permission_sets(ref_sets, existing_ids)

    if not to_clone:
        return PermissionCloneResult(
            status="skipped",
            total_found=len(ref_sets),
            skipped=skipped,
        )

    # 4. Dry-run or approval-rejected
    if dry_run:
        skipped.extend([
            {"name": ps.permission_set_name, "reason": "Dry-run mode"}
            for ps in to_clone
        ])
        return PermissionCloneResult(
            status="skipped",
            total_found=len(ref_sets),
            skipped=skipped,
        )

    if skipped_by_approval:
        skipped.extend([
            {"name": ps.permission_set_name, "reason": "Human rejected approval"}
            for ps in to_clone
        ])
        return PermissionCloneResult(
            status="skipped",
            total_found=len(ref_sets),
            skipped=skipped,
        )

    # 5. Clone
    result = clone_permission_sets(api_client, new_user_id, to_clone)
    result.total_found = len(ref_sets)
    result.skipped = skipped + result.skipped
    return result
