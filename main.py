# =============================================================================
# Salesforce AI User Creation Agent — Entry Point
# =============================================================================
"""
Main entry point for the Salesforce AI User Creation Agent.

Usage::

    python main.py             # Normal mode
    python main.py --dry-run   # Dry-run mode (no mutations)
"""

import sys

from app.cli import parse_args
from app.user_creation_flow import UserCreationFlow


def main() -> None:
    """Parse arguments and run the user creation workflow."""
    args = parse_args()

    flow = UserCreationFlow(dry_run_override=args.dry_run)
    result = flow.run()

    # Exit with appropriate code
    status = result.get("status", "failed")
    if status in ("success", "completed_with_warnings"):
        sys.exit(0)
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
