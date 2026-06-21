# =============================================================================
# Salesforce AI User Creation Agent — Human Approval
# =============================================================================
"""
Human-in-the-loop approval prompts.

Each approval function displays a formatted summary and asks
the human to confirm or reject the action.
"""

from __future__ import annotations

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm
from rich.table import Table

from app.models import NewUserInput, ReferenceUser, PermissionSetEntry, TerritoryEntry

console = Console()


def approve_user_creation(
    new_user: NewUserInput,
    ref_user: ReferenceUser,
    password_notification: bool,
    org_name: str,
) -> bool:
    """
    Show a summary and ask the human to approve user creation.

    Returns True if approved, False otherwise.
    """
    console.print()
    console.print(
        Panel(
            "[bold yellow]⚡ User Creation Approval Required[/bold yellow]",
            border_style="yellow",
        )
    )

    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_row("  Org:", f"[cyan]{org_name}[/cyan]")
    table.add_row("  Reference user:", f"[cyan]{ref_user.username}[/cyan]")
    table.add_row("  New user:", f"[cyan]{new_user.username}[/cyan]")
    table.add_row("  Name:", f"[cyan]{new_user.first_name} {new_user.last_name}[/cyan]")
    table.add_row("  Email:", f"[cyan]{new_user.email}[/cyan]")
    table.add_row("  Alias:", f"[cyan]{new_user.alias}[/cyan]")
    table.add_row("  Profile to clone:", f"[cyan]{ref_user.profile_name or 'N/A'}[/cyan]")
    table.add_row("  Role to clone:", f"[cyan]{ref_user.user_role_name or 'None'}[/cyan]")
    table.add_row(
        "  Password notification:",
        f"[green]enabled[/green]" if password_notification else "[yellow]not available[/yellow]",
    )
    console.print(table)
    console.print()

    return Confirm.ask("  Do you want to create this user?", default=False)


def approve_permission_sets(
    sets_to_clone: list[PermissionSetEntry],
    skipped: list[dict],
) -> bool:
    """
    Show Permission Sets summary and ask for approval.

    Returns True if approved.
    """
    console.print()
    console.print(
        Panel(
            "[bold yellow]⚡ Permission Set Assignment Approval[/bold yellow]",
            border_style="yellow",
        )
    )

    if sets_to_clone:
        console.print("  [bold]Permission Sets to assign:[/bold]")
        for ps in sets_to_clone:
            label = f" ({ps.permission_set_label})" if ps.permission_set_label else ""
            console.print(f"    • [cyan]{ps.permission_set_name}{label}[/cyan]")

    if skipped:
        console.print()
        console.print("  [bold]Skipped:[/bold]")
        for entry in skipped:
            console.print(
                f"    • [dim]{entry['name']} — {entry['reason']}[/dim]"
            )

    console.print()
    console.print(f"  Total to assign: [bold]{len(sets_to_clone)}[/bold]")
    console.print()

    return Confirm.ask("  Continue with Permission Set assignments?", default=True)


def approve_territory_assignments(
    territories_to_clone: list[TerritoryEntry],
    skipped: list[dict],
) -> bool:
    """
    Show Territory summary and ask for approval.

    Returns True if approved.
    """
    console.print()
    console.print(
        Panel(
            "[bold yellow]⚡ Territory Assignment Approval[/bold yellow]",
            border_style="yellow",
        )
    )

    if territories_to_clone:
        console.print("  [bold]Territories to assign:[/bold]")
        for terr in territories_to_clone:
            console.print(f"    • [cyan]{terr.territory_name}[/cyan]")

    if skipped:
        console.print()
        console.print("  [bold]Skipped:[/bold]")
        for entry in skipped:
            console.print(
                f"    • [dim]{entry['name']} — {entry['reason']}[/dim]"
            )

    console.print()
    console.print(f"  Total to assign: [bold]{len(territories_to_clone)}[/bold]")
    console.print()

    return Confirm.ask("  Continue with Territory assignments?", default=True)
