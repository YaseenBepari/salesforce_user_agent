# =============================================================================
# Salesforce AI User Creation Agent — Screenshot Helpers
# =============================================================================
"""
Utilities for capturing and managing Playwright screenshots.

Screenshots are saved to a configurable directory with timestamped filenames.
"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.sync_api import Page

logger = logging.getLogger("sf_agent")


def ensure_screenshot_dir(screenshot_dir: str = "screenshots") -> Path:
    """Create the screenshot directory if it does not exist and return its path."""
    path = Path(screenshot_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path


def take_screenshot(
    page: "Page",
    name: str,
    screenshot_dir: str = "screenshots",
) -> str:
    """
    Capture a full-page screenshot and save it to disk.

    Parameters
    ----------
    page : playwright.sync_api.Page
        The Playwright page to screenshot.
    name : str
        A short descriptive name (e.g. ``login_page``, ``new_user_form``).
    screenshot_dir : str
        Directory to store screenshots.

    Returns
    -------
    str
        The absolute path to the saved screenshot file.
    """
    dir_path = ensure_screenshot_dir(screenshot_dir)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{name}_{timestamp}.png"
    filepath = dir_path / filename

    try:
        page.screenshot(path=str(filepath), full_page=True)
        logger.info("Screenshot saved: %s", filepath)
    except Exception as exc:
        logger.warning("Failed to capture screenshot '%s': %s", name, exc)
        return ""

    return str(filepath.resolve())
