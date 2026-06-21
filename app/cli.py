# =============================================================================
# Salesforce AI User Creation Agent — CLI Interface
# =============================================================================
"""
Interactive command-line interface for collecting user input.

Uses ``rich`` for formatted prompts and display.
Supports ``--dry-run`` flag from command-line arguments.
"""

from __future__ import annotations

import argparse
import sys
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt, Confirm
from rich.table import Table

from app.config import load_orgs, get_org_by_name
from app.models import NewUserInput, OrgConfig

console = Console()


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Salesforce AI User Creation Agent",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help="Run in dry-run mode (no mutations).",
    )
    return parser.parse_args()


def display_banner() -> None:
    """Display the application banner."""
    console.print(
        Panel.fit(
            "[bold cyan]Salesforce AI User Creation Agent[/bold cyan]\n"
            "[dim]Automated user provisioning with AI-powered reasoning[/dim]",
            border_style="bright_blue",
        )
    )
    console.print()


def select_org(orgs: list[OrgConfig]) -> OrgConfig:
    """
    Ask the user to select a Salesforce org.

    Returns the selected :class:`OrgConfig`.
    """
    if not orgs:
        console.print("[bold red]Error:[/bold red] No Salesforce orgs configured.")
        console.print("Please configure orgs in your .env file.")
        sys.exit(1)

    console.print("[bold]Select Salesforce org:[/bold]")
    table = Table(show_header=False, box=None, padding=(0, 2))
    for idx, org in enumerate(orgs, 1):
        table.add_row(f"  {idx}.", f"[cyan]{org.name}[/cyan]", f"[dim]{org.login_url}[/dim]")
    console.print(table)
    console.print()

    while True:
        choice = Prompt.ask("Enter choice (number or name)")
        # Try as number
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(orgs):
                selected = orgs[idx]
                console.print(f"  → Selected: [bold green]{selected.name}[/bold green]")
                return selected
        except ValueError:
            pass

        # Try as name
        selected = get_org_by_name(choice, orgs)
        if selected:
            console.print(f"  → Selected: [bold green]{selected.name}[/bold green]")
            return selected

        console.print(f"  [red]Invalid choice: '{choice}'. Try again.[/red]")


def collect_new_user_details() -> tuple[str, NewUserInput, bool]:
    """
    Collect new user details from the CLI.

    Returns
    -------
    tuple[str, NewUserInput, bool]
        (reference_username, new_user_input, dry_run_from_prompt)
    """
    console.print()
    console.print("[bold]Enter user details:[/bold]")
    console.print()

    ref_username = Prompt.ask("  Reference user username")

    console.print()
    first_name = Prompt.ask("  New user first name")
    last_name = Prompt.ask("  New user last name")
    email = Prompt.ask("  New user email")
    username = Prompt.ask("  New user username")
    alias = Prompt.ask("  Alias (max 8 chars)")
    community_nickname = Prompt.ask(
        "  Community nickname", default="", show_default=False
    )
    dry_run = Confirm.ask("  Dry run?", default=False)

    new_user = NewUserInput(
        first_name=first_name.strip(),
        last_name=last_name.strip(),
        email=email.strip(),
        username=username.strip(),
        alias=alias.strip()[:8],
        community_nickname=community_nickname.strip() or None,
        active=True,
    )

    return ref_username.strip(), new_user, dry_run
