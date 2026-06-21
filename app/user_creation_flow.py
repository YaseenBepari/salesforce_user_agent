# =============================================================================
# Salesforce AI User Creation Agent — User Creation Flow Orchestrator
# =============================================================================
"""
Master orchestrator that coordinates the entire user creation workflow.

Steps:
  1.  Collect CLI inputs
  2.  Validate all inputs
  3.  Claude reviews the plan
  4.  Login to Salesforce via Playwright
  5.  Authenticate to Salesforce API (reuse browser session or OAuth)
  6.  Query reference user via API
  7.  Check for duplicate username
  8.  Navigate to New User form in the UI
  9.  Fill form with cloned values
  10. Enable password notification checkbox
  11. Screenshot + human approval
  12. Save user (or skip in dry-run)
  13. Detect save result
  14. Query new user ID via API
  15. Clone Permission Sets (with approval)
  16. Clone Territories (with approval)
  17. Claude summarizes result
  18. Output final JSON
"""

from __future__ import annotations

import logging
import sys
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm

from app.ai_agent import AIAgent
from app.claude_client import ClaudeClient
from app.cli import (
    collect_new_user_details,
    display_banner,
    select_org,
)
from app.config import (
    AppConfig,
    ClaudeConfig,
    load_app_config,
    load_claude_config,
    load_orgs,
)
from app.human_approval import (
    approve_permission_sets,
    approve_territory_assignments,
    approve_user_creation,
)
from app.logger import setup_logging
from app.models import (
    FinalResult,
    NewUserInput,
    OrgConfig,
    PermissionCloneResult,
    ReferenceUser,
    TerritoryCloneResult,
    UserCreationResult,
)
from app.permission_clone import (
    filter_permission_sets,
    get_reference_permission_sets,
    get_new_user_existing_permission_sets,
    run_permission_clone,
)
from app.result_formatter import build_final_result, print_result
from app.salesforce_api import SalesforceApiClient
from app.salesforce_auth import (
    SalesforceAuthError,
    SalesforceSession,
    authenticate,
    authenticate_with_session_id,
)
from app.salesforce_ui import SalesforceUI
from app.salesforce_user_queries import (
    check_username_exists,
    get_new_user,
    get_reference_user,
)
from app.territory_clone import (
    get_reference_territories,
    get_new_user_existing_territories,
    run_territory_clone,
)
from app.validators import validate_all_inputs

console = Console()
logger = logging.getLogger("sf_agent")


class UserCreationFlow:
    """
    Orchestrates the full Salesforce user creation workflow.

    Each step is a method that can be called independently for testing,
    but :meth:`run` executes the complete flow.
    """

    def __init__(self, dry_run_override: bool = False):
        # Configuration
        self.app_config: AppConfig = load_app_config()
        self.claude_config: ClaudeConfig = load_claude_config()
        self.orgs = load_orgs()

        # Override dry-run from CLI flag
        if dry_run_override:
            self.app_config.dry_run = True

        # Components (initialized during flow)
        self.selected_org: Optional[OrgConfig] = None
        self.ref_username: str = ""
        self.new_user_input: Optional[NewUserInput] = None
        self.ref_user: Optional[ReferenceUser] = None
        self.sf_ui: Optional[SalesforceUI] = None
        self.api_client: Optional[SalesforceApiClient] = None
        self.ai_agent: Optional[AIAgent] = None

        # Results
        self.creation_result: Optional[UserCreationResult] = None
        self.perm_result: Optional[PermissionCloneResult] = None
        self.terr_result: Optional[TerritoryCloneResult] = None
        self.screenshots: list[str] = []
        self.errors: list[str] = []

    # ==================================================================
    # Main entry point
    # ==================================================================

    def run(self) -> dict:
        """
        Execute the complete user creation workflow.

        Returns the final result dictionary.
        """
        # Setup logging
        log = setup_logging(self.app_config.log_dir)

        display_banner()

        if self.app_config.dry_run:
            console.print(
                Panel(
                    "[bold yellow]🔒 DRY-RUN MODE — No changes will be made[/bold yellow]",
                    border_style="yellow",
                )
            )

        try:
            # Step 1: Collect inputs
            self._step_collect_inputs()

            # Step 2: Validate inputs
            self._step_validate_inputs()

            # Step 3: Claude reviews the plan
            self._step_ai_review_plan()

            # Step 4: Login to Salesforce via browser
            self._step_browser_login()

            # Step 5: Authenticate to Salesforce API
            self._step_api_authenticate()

            # Step 6: Query reference user
            self._step_query_reference_user()

            # Step 7: Check for duplicate username
            self._step_check_duplicate()

            # Step 8-10: UI user creation
            self._step_ui_create_user()

            # Step 11-12: Query new user after creation
            new_user_id = self._step_query_new_user()

            # Step 13: Clone Permission Sets
            if new_user_id:
                self._step_clone_permission_sets(new_user_id)

            # Step 14: Clone Territories
            if new_user_id:
                self._step_clone_territories(new_user_id)

            # Step 15: Claude summarizes
            self._step_ai_summarize()

        except KeyboardInterrupt:
            logger.info("User interrupted the workflow.")
            self.errors.append("Workflow interrupted by user.")
        except Exception as exc:
            logger.exception("Unexpected error in workflow: %s", exc)
            self.errors.append(f"Unexpected error: {exc}")
        finally:
            # Clean up browser
            if self.sf_ui:
                try:
                    self.sf_ui.close_browser()
                except Exception:
                    pass

        # Build and print final result
        result = build_final_result(
            org_name=self.selected_org.name if self.selected_org else "unknown",
            ref_user=self.ref_user,
            creation_result=self.creation_result,
            perm_result=self.perm_result,
            terr_result=self.terr_result,
            screenshots=self.screenshots,
            log_files=[],  # Could collect log file paths here
            errors=self.errors,
        )
        print_result(result)
        return result

    # ==================================================================
    # Individual steps
    # ==================================================================

    def _step_collect_inputs(self) -> None:
        """Step 1: Collect org selection and user details from CLI."""
        logger.info("Step 1: Collecting inputs...")

        self.selected_org = select_org(self.orgs)
        self.ref_username, self.new_user_input, cli_dry_run = (
            collect_new_user_details()
        )

        # CLI dry-run overrides config
        if cli_dry_run:
            self.app_config.dry_run = True

        logger.info(
            "Inputs collected — Org: %s, Ref: %s, New: %s, DryRun: %s",
            self.selected_org.name,
            self.ref_username,
            self.new_user_input.username,
            self.app_config.dry_run,
        )

    def _step_validate_inputs(self) -> None:
        """Step 2: Validate all inputs."""
        logger.info("Step 2: Validating inputs...")

        errors = validate_all_inputs(
            org=self.selected_org,
            ref_username=self.ref_username,
            new_user=self.new_user_input,
            available_orgs=self.orgs,
        )

        if errors:
            console.print()
            console.print("[bold red]Validation errors:[/bold red]")
            for err in errors:
                console.print(f"  [red]• {err}[/red]")
            console.print()
            logger.error("Validation failed: %s", errors)
            raise ValueError("Input validation failed.")

        console.print("  [green]✓ All inputs validated.[/green]")
        logger.info("Validation passed.")

    def _step_ai_review_plan(self) -> None:
        """Step 3: Ask Claude to review the plan."""
        logger.info("Step 3: AI plan review...")

        claude_client = ClaudeClient(
            api_key=self.claude_config.api_key,
            base_url=self.claude_config.base_url,
            model=self.claude_config.model,
        )
        self.ai_agent = AIAgent(claude_client)

        context = {
            "selected_org": self.selected_org.name,
            "reference_username": self.ref_username,
            "new_user": {
                "firstName": self.new_user_input.first_name,
                "lastName": self.new_user_input.last_name,
                "email": self.new_user_input.email,
                "username": self.new_user_input.username,
                "alias": self.new_user_input.alias,
            },
            "dry_run": self.app_config.dry_run,
        }

        plan = self.ai_agent.review_input_and_plan(context)
        console.print()
        console.print(
            Panel(plan, title="[bold]AI Action Plan[/bold]", border_style="blue")
        )
        console.print()

    def _step_browser_login(self) -> None:
        """Step 4: Launch browser and login to Salesforce."""
        logger.info("Step 4: Browser login...")

        self.sf_ui = SalesforceUI(screenshot_dir=self.app_config.screenshot_dir)
        self.sf_ui.launch_browser(headless=self.app_config.headless)
        self.sf_ui.login_to_salesforce(self.selected_org)
        self.screenshots.extend(self.sf_ui.screenshots)

    def _step_api_authenticate(self) -> None:
        """Step 5: Authenticate to the Salesforce REST API."""
        logger.info("Step 5: API authentication...")

        # Try to reuse the browser session first
        session: Optional[SalesforceSession] = None

        if self.sf_ui:
            session_id = self.sf_ui.extract_session_id()
            instance_url = self.sf_ui.get_instance_url()
            if session_id and instance_url:
                logger.info("Reusing browser session for API access.")
                session = authenticate_with_session_id(instance_url, session_id)

        # Fallback to OAuth if session extraction failed
        if session is None:
            logger.info("Browser session not available — using OAuth.")
            try:
                session = authenticate(
                    self.selected_org,
                    api_version=self.app_config.sf_api_version,
                )
            except SalesforceAuthError as exc:
                logger.error("API authentication failed: %s", exc)
                self.errors.append(f"API authentication failed: {exc}")
                raise

        self.api_client = SalesforceApiClient(
            session=session,
            api_version=self.app_config.sf_api_version,
        )
        logger.info("API client initialized.")

    def _step_query_reference_user(self) -> None:
        """Step 6: Query the reference user via API."""
        logger.info("Step 6: Querying reference user...")

        self.ref_user = get_reference_user(self.api_client, self.ref_username)

        if self.ref_user is None:
            error = f"Reference user '{self.ref_username}' not found."
            console.print(f"  [bold red]✗ {error}[/bold red]")
            self.errors.append(error)
            raise ValueError(error)

        if not self.ref_user.is_active:
            console.print(
                f"  [bold yellow]⚠ Reference user '{self.ref_username}' is INACTIVE.[/bold yellow]"
            )
            if not Confirm.ask("  Continue anyway?", default=False):
                raise ValueError("User chose not to continue with inactive reference user.")

        # Clone settings to new user input
        self.new_user_input.profile_name = self.ref_user.profile_name
        self.new_user_input.role_name = self.ref_user.user_role_name
        self.new_user_input.time_zone_sid_key = self.ref_user.time_zone_sid_key
        self.new_user_input.locale_sid_key = self.ref_user.locale_sid_key
        self.new_user_input.language_locale_key = self.ref_user.language_locale_key
        self.new_user_input.email_encoding_key = self.ref_user.email_encoding_key

        console.print(
            f"  [green]✓ Reference user found: {self.ref_user.username} "
            f"(Profile: {self.ref_user.profile_name})[/green]"
        )

    def _step_check_duplicate(self) -> None:
        """Step 7: Check if the new username already exists."""
        logger.info("Step 7: Checking for duplicate username...")

        if check_username_exists(self.api_client, self.new_user_input.username):
            error = (
                f"Username '{self.new_user_input.username}' already exists. "
                f"Cannot create duplicate."
            )
            console.print(f"  [bold red]✗ {error}[/bold red]")
            self.errors.append(error)
            raise ValueError(error)

        console.print("  [green]✓ Username is available.[/green]")

    def _step_ui_create_user(self) -> None:
        """Steps 8-12: Navigate to form, fill, approve, save."""
        logger.info("Steps 8-12: UI user creation...")

        # Navigate to New User form
        self.sf_ui.navigate_to_setup_users()
        self.sf_ui.open_new_user_form()

        # Fill form
        self.sf_ui.fill_new_user_form(self.new_user_input, self.ref_user)

        # Enable password notification
        password_sent = self.sf_ui.enable_generate_password_email()

        # Take pre-save screenshot
        screenshot_path = self.sf_ui.review_before_save()
        self.screenshots.extend(self.sf_ui.screenshots)

        # Human approval
        approved = approve_user_creation(
            new_user=self.new_user_input,
            ref_user=self.ref_user,
            password_notification=password_sent,
            org_name=self.selected_org.name,
        )

        if not approved:
            logger.info("Human rejected user creation.")
            self.creation_result = UserCreationResult(
                username=self.new_user_input.username,
                email=self.new_user_input.email,
                created=False,
                error="Human rejected approval.",
            )
            raise ValueError("User creation rejected by human.")

        if self.app_config.dry_run:
            console.print(
                "  [yellow]🔒 DRY-RUN: Would save user here. Skipping.[/yellow]"
            )
            self.creation_result = UserCreationResult(
                username=self.new_user_input.username,
                email=self.new_user_input.email,
                password_reset_email_sent=password_sent,
                created=False,
                error="Dry-run mode — user not created.",
            )
            return

        # Save
        self.sf_ui.save_user()
        save_result = self.sf_ui.detect_save_result()
        self.screenshots.extend(self.sf_ui.screenshots)

        if not save_result.get("success"):
            error_msg = save_result.get("message", "Unknown save error.")
            self.creation_result = UserCreationResult(
                username=self.new_user_input.username,
                email=self.new_user_input.email,
                created=False,
                error=error_msg,
            )

            # Ask Claude to interpret the error
            if self.ai_agent:
                explanation = self.ai_agent.interpret_salesforce_error({
                    "error_message": error_msg,
                    "step": "User creation save",
                    "additional_info": {
                        "username": self.new_user_input.username,
                        "profile": self.ref_user.profile_name,
                    },
                })
                console.print(
                    Panel(
                        explanation,
                        title="[bold red]AI Error Analysis[/bold red]",
                        border_style="red",
                    )
                )

            self.errors.append(f"Save failed: {error_msg}")
            raise ValueError(f"User creation failed: {error_msg}")

        self.creation_result = UserCreationResult(
            username=self.new_user_input.username,
            email=self.new_user_input.email,
            password_reset_email_sent=password_sent,
            created=True,
        )
        console.print("  [bold green]✓ User created successfully![/bold green]")

    def _step_query_new_user(self) -> Optional[str]:
        """Step 13: Query the new user to get their ID."""
        logger.info("Step 13: Querying new user...")

        if not self.creation_result or not self.creation_result.created:
            logger.info("User was not created — skipping new user query.")
            return None

        new_user_record = get_new_user(
            self.api_client, self.new_user_input.username
        )

        if new_user_record is None:
            error = (
                f"New user '{self.new_user_input.username}' not found after save. "
                f"Please verify manually."
            )
            console.print(f"  [bold yellow]⚠ {error}[/bold yellow]")
            self.errors.append(error)
            return None

        new_user_id = new_user_record["Id"]
        self.creation_result.id = new_user_id
        console.print(f"  [green]✓ New user ID: {new_user_id}[/green]")
        return new_user_id

    def _step_clone_permission_sets(self, new_user_id: str) -> None:
        """Step 14: Clone Permission Sets from reference user."""
        logger.info("Step 14: Cloning Permission Sets...")

        if self.app_config.dry_run:
            self.perm_result = run_permission_clone(
                api_client=self.api_client,
                ref_username=self.ref_username,
                new_user_id=new_user_id,
                dry_run=True,
            )
            console.print(
                "  [yellow]🔒 DRY-RUN: Permission Sets not assigned.[/yellow]"
            )
            return

        # Fetch and filter first for approval display
        ref_sets = get_reference_permission_sets(self.api_client, self.ref_username)
        if not ref_sets:
            self.perm_result = PermissionCloneResult(status="skipped", total_found=0)
            console.print("  [dim]No Permission Sets to clone.[/dim]")
            return

        existing_ids = get_new_user_existing_permission_sets(
            self.api_client, new_user_id
        )
        to_clone, skipped = filter_permission_sets(ref_sets, existing_ids)

        if not to_clone:
            self.perm_result = PermissionCloneResult(
                status="skipped",
                total_found=len(ref_sets),
                skipped=skipped,
            )
            console.print("  [dim]All Permission Sets already assigned or skipped.[/dim]")
            return

        # Human approval
        approved = approve_permission_sets(to_clone, skipped)
        if not approved:
            self.perm_result = run_permission_clone(
                api_client=self.api_client,
                ref_username=self.ref_username,
                new_user_id=new_user_id,
                skipped_by_approval=True,
            )
            return

        self.perm_result = run_permission_clone(
            api_client=self.api_client,
            ref_username=self.ref_username,
            new_user_id=new_user_id,
        )
        console.print(
            f"  [green]✓ Permission Sets: "
            f"{len(self.perm_result.copied)} copied, "
            f"{len(self.perm_result.skipped)} skipped, "
            f"{len(self.perm_result.failed)} failed[/green]"
        )

    def _step_clone_territories(self, new_user_id: str) -> None:
        """Step 15: Clone Territories from reference user."""
        logger.info("Step 15: Cloning Territories...")

        if self.app_config.dry_run:
            self.terr_result = run_territory_clone(
                api_client=self.api_client,
                ref_username=self.ref_username,
                new_user_id=new_user_id,
                dry_run=True,
            )
            console.print(
                "  [yellow]🔒 DRY-RUN: Territories not assigned.[/yellow]"
            )
            return

        # Fetch first for approval display
        ref_territories = get_reference_territories(self.api_client, self.ref_username)
        if not ref_territories:
            self.terr_result = TerritoryCloneResult(status="skipped", total_found=0)
            console.print("  [dim]No Territories to clone.[/dim]")
            return

        existing_ids = get_new_user_existing_territories(
            self.api_client, new_user_id
        )

        # Filter duplicates
        to_clone = [t for t in ref_territories if t.territory2_id not in existing_ids]
        skipped = [
            {"name": t.territory_name, "reason": "Already assigned to new user"}
            for t in ref_territories
            if t.territory2_id in existing_ids
        ]

        if not to_clone:
            self.terr_result = TerritoryCloneResult(
                status="skipped",
                total_found=len(ref_territories),
                skipped=skipped,
            )
            console.print("  [dim]All Territories already assigned or skipped.[/dim]")
            return

        # Human approval
        approved = approve_territory_assignments(to_clone, skipped)
        if not approved:
            self.terr_result = run_territory_clone(
                api_client=self.api_client,
                ref_username=self.ref_username,
                new_user_id=new_user_id,
                skipped_by_approval=True,
            )
            return

        self.terr_result = run_territory_clone(
            api_client=self.api_client,
            ref_username=self.ref_username,
            new_user_id=new_user_id,
        )
        console.print(
            f"  [green]✓ Territories: "
            f"{len(self.terr_result.copied)} copied, "
            f"{len(self.terr_result.skipped)} skipped, "
            f"{len(self.terr_result.failed)} failed[/green]"
        )

    def _step_ai_summarize(self) -> None:
        """Step 16: Ask Claude to summarize the final result."""
        logger.info("Step 16: AI summary...")

        if not self.ai_agent:
            return

        result = build_final_result(
            org_name=self.selected_org.name if self.selected_org else "unknown",
            ref_user=self.ref_user,
            creation_result=self.creation_result,
            perm_result=self.perm_result,
            terr_result=self.terr_result,
            screenshots=self.screenshots,
            log_files=[],
            errors=self.errors,
        )

        summary = self.ai_agent.summarize_final_result(result)
        console.print()
        console.print(
            Panel(
                summary,
                title="[bold]AI Summary[/bold]",
                border_style="green",
            )
        )
