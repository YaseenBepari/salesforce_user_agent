# =============================================================================
# Salesforce AI User Creation Agent — Territory Cloning
# =============================================================================
"""
Clone Territory assignments from a reference user to a new user.

Logic:
  1. Query reference user's Territory associations.
  2. Query existing associations for the new user (avoid duplicates).
  3. Create missing associations via REST API.
  4. Continue on individual failures — never abort the whole batch.
  5. Return a detailed result with copied/skipped/failed.
"""

from __future__ import annotations

import logging

from app.models import TerritoryCloneResult, TerritoryEntry
from app.salesforce_api import SalesforceApiClient, SalesforceAPIError
from app.soql_templates import (
    territory_assignments_by_username,
    existing_territories_by_user_id,
)

logger = logging.getLogger("sf_agent")


def get_reference_territories(
    api_client: SalesforceApiClient, username: str
) -> list[TerritoryEntry]:
    """
    Fetch Territory assignments for the reference user.

    Returns a list of :class:`TerritoryEntry` objects.
    """
    query = territory_assignments_by_username(username)
    records = api_client.run_soql_query(query)

    entries = []
    for rec in records:
        t2 = rec.get("Territory2", {}) or {}
        entries.append(
            TerritoryEntry(
                territory2_id=rec["Territory2Id"],
                territory_name=t2.get("Name", "Unknown"),
            )
        )

    logger.info(
        "Reference user has %d Territory assignment(s).", len(entries)
    )
    return entries


def get_new_user_existing_territories(
    api_client: SalesforceApiClient, user_id: str
) -> set[str]:
    """
    Fetch existing Territory IDs already assigned to the new user.

    Returns a set of Territory2 IDs.
    """
    query = existing_territories_by_user_id(user_id)
    records = api_client.run_soql_query(query)
    existing = {rec["Territory2Id"] for rec in records}
    logger.info("New user has %d existing Territory assignment(s).", len(existing))
    return existing


def clone_territories(
    api_client: SalesforceApiClient,
    new_user_id: str,
    territories_to_clone: list[TerritoryEntry],
) -> TerritoryCloneResult:
    """
    Create Territory associations for the new user.

    If an individual assignment fails, log the error and continue.

    Parameters
    ----------
    api_client : SalesforceApiClient
    new_user_id : str
        The new user's Salesforce ID.
    territories_to_clone : list[TerritoryEntry]
        Filtered territories to assign.

    Returns
    -------
    TerritoryCloneResult
    """
    copied: list[str] = []
    failed: list[dict] = []

    for terr in territories_to_clone:
        payload = {
            "UserId": new_user_id,
            "Territory2Id": terr.territory2_id,
        }

        try:
            logger.info(
                "Assigning Territory '%s' (ID: %s) to user %s...",
                terr.territory_name,
                terr.territory2_id,
                new_user_id,
            )
            result = api_client.create_record("UserTerritory2Association", payload)
            if result.get("success") or result.get("id"):
                copied.append(terr.territory_name)
                logger.info("✓ Assigned territory '%s'.", terr.territory_name)
            else:
                error_msg = str(result.get("errors", "Unknown error"))
                failed.append({
                    "name": terr.territory_name,
                    "reason": error_msg,
                })
                logger.error(
                    "✗ Failed to assign territory '%s': %s",
                    terr.territory_name,
                    error_msg,
                )
        except SalesforceAPIError as exc:
            failed.append({
                "name": terr.territory_name,
                "reason": str(exc),
            })
            logger.error(
                "✗ Failed to assign territory '%s': %s",
                terr.territory_name,
                exc,
            )
        except Exception as exc:
            failed.append({
                "name": terr.territory_name,
                "reason": f"Unexpected error: {exc}",
            })
            logger.error(
                "✗ Unexpected error assigning territory '%s': %s",
                terr.territory_name,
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

    return TerritoryCloneResult(
        status=status,
        total_found=len(territories_to_clone),
        copied=copied,
        failed=failed,
    )


def run_territory_clone(
    api_client: SalesforceApiClient,
    ref_username: str,
    new_user_id: str,
    dry_run: bool = False,
    skipped_by_approval: bool = False,
) -> TerritoryCloneResult:
    """
    Full Territory cloning workflow.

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
    TerritoryCloneResult
    """
    # 1. Fetch reference territories
    ref_territories = get_reference_territories(api_client, ref_username)

    if not ref_territories:
        logger.info("No Territory assignments found for reference user.")
        return TerritoryCloneResult(status="skipped", total_found=0)

    # 2. Fetch existing territories for new user
    existing_ids = get_new_user_existing_territories(api_client, new_user_id)

    # 3. Filter duplicates
    to_clone: list[TerritoryEntry] = []
    skipped: list[dict] = []

    for terr in ref_territories:
        if terr.territory2_id in existing_ids:
            skipped.append({
                "name": terr.territory_name,
                "reason": "Already assigned to new user",
            })
            logger.info(
                "Skipping territory '%s' — already assigned.",
                terr.territory_name,
            )
        else:
            to_clone.append(terr)

    if not to_clone:
        return TerritoryCloneResult(
            status="skipped",
            total_found=len(ref_territories),
            skipped=skipped,
        )

    # 4. Dry-run or approval-rejected
    if dry_run:
        skipped.extend([
            {"name": t.territory_name, "reason": "Dry-run mode"}
            for t in to_clone
        ])
        return TerritoryCloneResult(
            status="skipped",
            total_found=len(ref_territories),
            skipped=skipped,
        )

    if skipped_by_approval:
        skipped.extend([
            {"name": t.territory_name, "reason": "Human rejected approval"}
            for t in to_clone
        ])
        return TerritoryCloneResult(
            status="skipped",
            total_found=len(ref_territories),
            skipped=skipped,
        )

    # 5. Clone
    result = clone_territories(api_client, new_user_id, to_clone)
    result.total_found = len(ref_territories)
    result.skipped = skipped + result.skipped
    return result
