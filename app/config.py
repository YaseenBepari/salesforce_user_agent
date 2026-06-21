# =============================================================================
# Salesforce AI User Creation Agent — Configuration
# =============================================================================
"""
Loads environment variables and org configuration.

All secrets come from .env — nothing is hardcoded.
Orgs are discovered dynamically from SF_ORG_N_* environment variables.
"""

import os
import re
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from pydantic import BaseModel, Field

from app.models import OrgConfig

# ---------------------------------------------------------------------------
# Load .env from the project root (one level above app/)
# ---------------------------------------------------------------------------
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_PROJECT_ROOT / ".env")


# ---------------------------------------------------------------------------
# Claude AI Configuration
# ---------------------------------------------------------------------------
class ClaudeConfig(BaseModel):
    """Claude API configuration loaded from environment variables."""

    api_key: str = Field(default="", description="Claude API key")
    base_url: str = Field(
        default="https://aihub-test-llm-gateway.aws.baxter.com/v1",
        description="Claude-compatible gateway URL",
    )
    model: str = Field(default="claude-opus-4-7", description="Claude model name")


# ---------------------------------------------------------------------------
# Application-level settings
# ---------------------------------------------------------------------------
class AppConfig(BaseModel):
    """Application-level settings loaded from environment variables."""

    sf_api_version: str = Field(default="60.0", description="Salesforce API version")
    headless: bool = Field(default=False, description="Run browser headless")
    dry_run: bool = Field(default=False, description="Dry-run mode — no mutations")
    screenshot_dir: str = Field(default="screenshots", description="Screenshot directory")
    log_dir: str = Field(default="logs", description="Log directory")


# ---------------------------------------------------------------------------
# Org discovery — dynamically reads SF_ORG_N_* from env
# ---------------------------------------------------------------------------
def _discover_orgs() -> list[OrgConfig]:
    """
    Scan environment for SF_ORG_<N>_NAME variables and build OrgConfig list.

    Pattern: SF_ORG_1_NAME, SF_ORG_1_LOGIN_URL, SF_ORG_1_USERNAME, …
    """
    orgs: list[OrgConfig] = []
    # Collect all org indices
    indices: set[int] = set()
    pattern = re.compile(r"^SF_ORG_(\d+)_NAME$")
    for key in os.environ:
        match = pattern.match(key)
        if match:
            indices.add(int(match.group(1)))

    for idx in sorted(indices):
        prefix = f"SF_ORG_{idx}"
        name = os.getenv(f"{prefix}_NAME", "")
        if not name:
            continue
        orgs.append(
            OrgConfig(
                name=name,
                login_url=os.getenv(f"{prefix}_LOGIN_URL", "https://test.salesforce.com"),
                allowed_domain=os.getenv(f"{prefix}_ALLOWED_DOMAIN", name.lower()),
                username=os.getenv(f"{prefix}_USERNAME", ""),
                password=os.getenv(f"{prefix}_PASSWORD", ""),
                security_token=os.getenv(f"{prefix}_SECURITY_TOKEN", ""),
            )
        )
    return orgs


# ---------------------------------------------------------------------------
# Build the global configuration singletons
# ---------------------------------------------------------------------------
def load_claude_config() -> ClaudeConfig:
    """Load Claude configuration from environment variables."""
    return ClaudeConfig(
        api_key=os.getenv("CLAUDE_API_KEY", ""),
        base_url=os.getenv(
            "CLAUDE_BASE_URL",
            "https://aihub-test-llm-gateway.aws.baxter.com/v1",
        ),
        model=os.getenv("CLAUDE_MODEL", "claude-opus-4-7"),
    )


def load_app_config() -> AppConfig:
    """Load application settings from environment variables."""
    return AppConfig(
        sf_api_version=os.getenv("SF_API_VERSION", "60.0"),
        headless=os.getenv("HEADLESS", "false").lower() in ("true", "1", "yes"),
        dry_run=os.getenv("DRY_RUN", "false").lower() in ("true", "1", "yes"),
        screenshot_dir=os.getenv("SCREENSHOT_DIR", "screenshots"),
        log_dir=os.getenv("LOG_DIR", "logs"),
    )


def load_orgs() -> list[OrgConfig]:
    """Load all configured Salesforce orgs from environment variables."""
    return _discover_orgs()


def get_org_by_name(name: str, orgs: list[OrgConfig]) -> Optional[OrgConfig]:
    """Find an org by display name (case-insensitive)."""
    for org in orgs:
        if org.name.upper() == name.upper():
            return org
    return None
