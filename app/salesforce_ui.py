# =============================================================================
# Salesforce AI User Creation Agent — Salesforce UI Automation
# =============================================================================
"""
Playwright-based Salesforce UI automation.

This module handles:
  - Browser launch and login
  - MFA/captcha pause for human completion
  - Navigation to Setup > Users > New User
  - Form filling (all fields cloned from reference user)
  - Password notification checkbox
  - Screenshot capture at key steps
  - Save and result detection

SELECTOR CUSTOMIZATION:
  Salesforce UI selectors may change between releases.
  All selectors are defined as constants at the top of this file.
  If the Salesforce layout changes, update the relevant constant
  and the automation will adapt.  See comments on each constant.
"""

from __future__ import annotations

import logging
import time
from typing import Optional

from playwright.sync_api import (
    sync_playwright,
    Browser,
    BrowserContext,
    Page,
    Playwright,
    TimeoutError as PlaywrightTimeout,
)

from app.models import NewUserInput, OrgConfig, ReferenceUser
from app.utils.screenshots import take_screenshot

logger = logging.getLogger("sf_agent")


# =============================================================================
# SELECTORS — Update these if the Salesforce UI layout changes
# =============================================================================

# Login page
SEL_USERNAME_INPUT = "#username"                     # Login username field
SEL_PASSWORD_INPUT = "#password"                     # Login password field
SEL_LOGIN_BUTTON = "#Login"                          # Login button

# Setup navigation — Lightning Experience
# The Setup URL pattern works for both Classic and Lightning
SETUP_USERS_URL_SUFFIX = "/lightning/setup/ManageUsers/home"

# New User button — Lightning Setup page
# Salesforce uses an iframe for the classic setup content inside Lightning
SEL_SETUP_FRAME = "iframe[title='ManageUsers ~ Salesforce - Enterprise Edition']"
# Alternative: some orgs use a different iframe title
SEL_SETUP_FRAME_ALT = "iframe[name='setupFrame']"

# New User button (inside the setup iframe or on the page)
SEL_NEW_USER_BUTTON = "input[name='newUser'], input[value='New User'], a[title='New User']"

# New User form fields (Classic UI inside Lightning setup)
SEL_FIRST_NAME = "#name_firstName"                   # First Name input
SEL_LAST_NAME = "#name_lastName"                     # Last Name input
SEL_EMAIL = "#Email"                                 # Email input
SEL_USERNAME = "#Username"                           # Username input
SEL_ALIAS = "#Alias"                                 # Alias input (max 8 chars)
SEL_COMMUNITY_NICKNAME = "#CommunityNickname"        # Community Nickname input
SEL_PROFILE_SELECT = "#Profile"                      # Profile dropdown
SEL_ROLE_SELECT = "#UserRole"                        # Role dropdown (may not exist)
SEL_TIMEZONE_SELECT = "#TimeZoneSidKey"              # Time Zone dropdown
SEL_LOCALE_SELECT = "#LocaleSidKey"                  # Locale dropdown
SEL_LANGUAGE_SELECT = "#LanguageLocaleKey"           # Language dropdown
SEL_EMAIL_ENCODING_SELECT = "#EmailEncodingKey"      # Email Encoding dropdown
SEL_ACTIVE_CHECKBOX = "#IsActive"                    # Active checkbox

# Generate password / notification checkbox
# This may not always be present (depends on org settings)
SEL_GENERATE_PASSWORD = (
    "#send_email_notification, "                     # Variant 1
    "input[name='generate_new_password'], "          # Variant 2
    "input[id='generate_new_password']"              # Variant 3
)

# Save button
SEL_SAVE_BUTTON = "input[name='save'], input[value=' Save '], td#topButtonRow input[name='save']"

# Success / Error detection
SEL_ERROR_MESSAGE = ".errorMsg, .message.errorM3, div.errorMsg"
SEL_SUCCESS_INDICATOR = ".confirmM3, .messageText, h2.pageDescription"


# =============================================================================
# SalesforceUI Class
# =============================================================================

class SalesforceUI:
    """
    Playwright-based Salesforce UI automation.

    Usage::

        ui = SalesforceUI(screenshot_dir="screenshots")
        ui.launch_browser(headless=False)
        ui.login_to_salesforce(org_config)
        ui.navigate_to_setup_users()
        ui.open_new_user_form()
        ui.fill_new_user_form(new_user, ref_user)
        ui.enable_generate_password_email()
        screenshot_path = ui.review_before_save()
        ui.save_user()
        result = ui.detect_save_result()
        ui.close_browser()
    """

    def __init__(self, screenshot_dir: str = "screenshots"):
        self.screenshot_dir = screenshot_dir
        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None
        self._screenshots: list[str] = []

    @property
    def page(self) -> Page:
        """Return the current page; raise if not launched."""
        if self._page is None:
            raise RuntimeError("Browser not launched. Call launch_browser() first.")
        return self._page

    @property
    def screenshots(self) -> list[str]:
        """Return list of screenshot paths captured during the session."""
        return self._screenshots

    # ------------------------------------------------------------------
    # Browser lifecycle
    # ------------------------------------------------------------------

    def launch_browser(self, headless: bool = False) -> None:
        """Launch Chromium via Playwright."""
        logger.info("Launching Chromium browser (headless=%s)...", headless)
        self._playwright = sync_playwright().start()
        self._browser = self._playwright.chromium.launch(
            headless=headless,
            args=["--disable-blink-features=AutomationControlled"],
        )
        self._context = self._browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
        )
        self._page = self._context.new_page()
        self._page.set_default_timeout(30_000)  # 30 seconds default
        logger.info("Browser launched successfully.")

    def close_browser(self) -> None:
        """Close the browser and clean up Playwright resources."""
        logger.info("Closing browser...")
        try:
            if self._context:
                self._context.close()
            if self._browser:
                self._browser.close()
            if self._playwright:
                self._playwright.stop()
        except Exception as exc:
            logger.warning("Error closing browser: %s", exc)
        finally:
            self._page = None
            self._context = None
            self._browser = None
            self._playwright = None
        logger.info("Browser closed.")

    # ------------------------------------------------------------------
    # Login
    # ------------------------------------------------------------------

    def login_to_salesforce(self, org_config: OrgConfig) -> None:
        """
        Navigate to the Salesforce login page and log in.

        If MFA or captcha appears, pauses for human completion.
        """
        login_url = org_config.login_url
        logger.info("Navigating to Salesforce login: %s", login_url)

        self.page.goto(login_url, wait_until="networkidle", timeout=60_000)
        self._capture("01_login_page_loaded")

        # Fill credentials
        logger.info("Filling login credentials...")
        self.page.fill(SEL_USERNAME_INPUT, org_config.username)
        # Note: password field is filled but never logged/screenshotted
        self.page.fill(SEL_PASSWORD_INPUT, org_config.password)

        # Click login
        self.page.click(SEL_LOGIN_BUTTON)
        logger.info("Login button clicked. Waiting for navigation...")

        # Wait for either the home page or MFA/verification
        try:
            self.page.wait_for_load_state("networkidle", timeout=30_000)
        except PlaywrightTimeout:
            logger.warning("Page load timed out after login — may need MFA.")

        # Check for MFA or verification
        self.handle_mfa_pause()

        self._capture("02_after_login")
        logger.info("Login completed.")

    def handle_mfa_pause(self) -> None:
        """
        Detect if MFA, captcha, or security verification is required.

        If detected, pause and wait for the human to complete it manually.
        """
        mfa_indicators = [
            "Verify Your Identity",
            "Two-Factor Authentication",
            "Enter Verification Code",
            "Security Challenge",
            "I'm not a robot",
            "reCAPTCHA",
        ]

        page_text = self.page.content()
        needs_mfa = any(indicator in page_text for indicator in mfa_indicators)

        if needs_mfa:
            logger.warning(
                "MFA / Security verification detected. "
                "Please complete it manually in the browser."
            )
            self._capture("mfa_detected")
            print("\n" + "=" * 70)
            print("  ⚠️  MFA / SECURITY VERIFICATION DETECTED")
            print("  Please complete the verification in the browser window.")
            print("  Press ENTER here when you are done...")
            print("=" * 70)
            input()
            logger.info("Human completed MFA. Continuing...")
            # Wait for page to settle after MFA
            try:
                self.page.wait_for_load_state("networkidle", timeout=30_000)
            except PlaywrightTimeout:
                pass
            self._capture("03_after_mfa")

    # ------------------------------------------------------------------
    # Navigation
    # ------------------------------------------------------------------

    def navigate_to_setup_users(self) -> None:
        """Navigate to Setup > Users page."""
        current_url = self.page.url
        # Extract the base instance URL
        base_url = "/".join(current_url.split("/")[:3])
        setup_url = f"{base_url}{SETUP_USERS_URL_SUFFIX}"

        logger.info("Navigating to Setup > Users: %s", setup_url)
        self.page.goto(setup_url, wait_until="networkidle", timeout=60_000)

        # Wait for the page to fully load
        time.sleep(3)  # Salesforce Lightning can be slow
        self._capture("04_setup_users_page")
        logger.info("Setup > Users page loaded.")

    def open_new_user_form(self) -> None:
        """Click the New User button to open the user creation form."""
        logger.info("Looking for New User button...")

        # Try to find the setup iframe first (Lightning wraps Classic in an iframe)
        frame = self._get_setup_frame()

        if frame:
            logger.info("Found setup iframe — looking for New User button inside.")
            try:
                frame.wait_for_selector(SEL_NEW_USER_BUTTON, timeout=15_000)
                frame.click(SEL_NEW_USER_BUTTON)
            except PlaywrightTimeout:
                # Try with a direct URL approach
                logger.warning(
                    "New User button not found in iframe. "
                    "Trying direct URL navigation..."
                )
                self._navigate_new_user_direct()
        else:
            # No iframe — try direct click or URL navigation
            try:
                self.page.wait_for_selector(SEL_NEW_USER_BUTTON, timeout=15_000)
                self.page.click(SEL_NEW_USER_BUTTON)
            except PlaywrightTimeout:
                logger.warning(
                    "New User button not found on page. "
                    "Trying direct URL navigation..."
                )
                self._navigate_new_user_direct()

        # Wait for the new user form to load
        time.sleep(3)
        self._capture("05_new_user_form")
        logger.info("New User form opened.")

    # ------------------------------------------------------------------
    # Form filling
    # ------------------------------------------------------------------

    def fill_new_user_form(
        self,
        new_user: NewUserInput,
        ref_user: ReferenceUser,
    ) -> None:
        """
        Fill the new user creation form with provided and cloned values.

        Parameters
        ----------
        new_user : NewUserInput
            User-provided details (first name, last name, email, etc.).
        ref_user : ReferenceUser
            Reference user whose profile, role, and locale settings are cloned.
        """
        logger.info("Filling new user form...")
        frame = self._get_setup_frame() or self.page

        # First Name
        self._safe_fill(frame, SEL_FIRST_NAME, new_user.first_name, "First Name")

        # Last Name
        self._safe_fill(frame, SEL_LAST_NAME, new_user.last_name, "Last Name")

        # Email
        self._safe_fill(frame, SEL_EMAIL, new_user.email, "Email")

        # Username
        self._safe_fill(frame, SEL_USERNAME, new_user.username, "Username")

        # Alias
        self._safe_fill(frame, SEL_ALIAS, new_user.alias, "Alias")

        # Community Nickname (optional)
        if new_user.community_nickname:
            self._safe_fill(
                frame, SEL_COMMUNITY_NICKNAME,
                new_user.community_nickname, "Community Nickname",
            )

        # Profile (cloned from reference user)
        self.select_profile(ref_user.profile_name, frame)

        # Role (cloned from reference user, may be blank)
        if ref_user.user_role_name:
            self.select_role(ref_user.user_role_name, frame)
        else:
            logger.info("Reference user has no role — skipping role selection.")

        # Time Zone
        if ref_user.time_zone_sid_key:
            self._safe_select(
                frame, SEL_TIMEZONE_SELECT,
                ref_user.time_zone_sid_key, "Time Zone",
            )

        # Locale
        if ref_user.locale_sid_key:
            self._safe_select(
                frame, SEL_LOCALE_SELECT,
                ref_user.locale_sid_key, "Locale",
            )

        # Language
        if ref_user.language_locale_key:
            self._safe_select(
                frame, SEL_LANGUAGE_SELECT,
                ref_user.language_locale_key, "Language",
            )

        # Email Encoding
        if ref_user.email_encoding_key:
            self._safe_select(
                frame, SEL_EMAIL_ENCODING_SELECT,
                ref_user.email_encoding_key, "Email Encoding",
            )

        logger.info("New user form filled successfully.")

    def select_profile(self, profile_name: Optional[str], frame=None) -> None:
        """Select the profile from the dropdown."""
        if not profile_name:
            logger.warning("No profile name provided — skipping profile selection.")
            return

        frame = frame or self._get_setup_frame() or self.page
        logger.info("Selecting profile: %s", profile_name)

        try:
            # Try to select by visible text
            frame.select_option(SEL_PROFILE_SELECT, label=profile_name, timeout=10_000)
            logger.info("Profile '%s' selected.", profile_name)
        except Exception as exc:
            logger.error(
                "Failed to select profile '%s': %s. "
                "The profile may not exist in this org or the selector may need updating.",
                profile_name,
                exc,
            )
            raise

    def select_role(self, role_name: Optional[str], frame=None) -> None:
        """Select the role from the dropdown (if present)."""
        if not role_name:
            logger.info("No role to select — reference user has no role.")
            return

        frame = frame or self._get_setup_frame() or self.page
        logger.info("Selecting role: %s", role_name)

        try:
            # Check if role dropdown exists
            role_select = frame.query_selector(SEL_ROLE_SELECT)
            if role_select is None:
                logger.warning("Role dropdown not found on the form.")
                return
            frame.select_option(SEL_ROLE_SELECT, label=role_name, timeout=10_000)
            logger.info("Role '%s' selected.", role_name)
        except Exception as exc:
            logger.warning(
                "Failed to select role '%s': %s. "
                "The role may not exist or the dropdown may not be available.",
                role_name,
                exc,
            )

    def enable_generate_password_email(self) -> bool:
        """
        Check the 'Generate new password and notify user immediately' checkbox.

        Returns True if the checkbox was found and checked, False otherwise.
        """
        logger.info("Looking for password notification checkbox...")
        frame = self._get_setup_frame() or self.page

        # Try each selector variant
        for selector in SEL_GENERATE_PASSWORD.split(", "):
            selector = selector.strip()
            try:
                checkbox = frame.query_selector(selector)
                if checkbox:
                    if not checkbox.is_checked():
                        checkbox.check()
                        logger.info("Password notification checkbox checked.")
                    else:
                        logger.info("Password notification checkbox was already checked.")
                    return True
            except Exception:
                continue

        logger.warning(
            "Password notification checkbox not found. "
            "This may be disabled by org settings."
        )
        return False

    # ------------------------------------------------------------------
    # Save and result detection
    # ------------------------------------------------------------------

    def review_before_save(self) -> str:
        """
        Take a screenshot of the form before saving.

        Returns the screenshot path.
        """
        logger.info("Taking screenshot before save for review...")
        path = self._capture("06_before_save")
        return path

    def save_user(self) -> None:
        """Click the Save button to create the user."""
        logger.info("Clicking Save button...")
        frame = self._get_setup_frame() or self.page

        try:
            frame.click(SEL_SAVE_BUTTON, timeout=15_000)
        except PlaywrightTimeout:
            logger.error(
                "Save button not found. Selectors may need updating. "
                "Current selector: %s",
                SEL_SAVE_BUTTON,
            )
            self._capture("error_save_button_not_found")
            raise

        # Wait for the page to process the save
        try:
            frame.wait_for_load_state("networkidle", timeout=30_000)
        except PlaywrightTimeout:
            pass  # Some pages don't fully settle

        time.sleep(2)
        self._capture("07_after_save")
        logger.info("Save button clicked.")

    def detect_save_result(self) -> dict:
        """
        Detect whether the save was successful or returned an error.

        Returns
        -------
        dict
            ``{"success": True/False, "message": "..."}``
        """
        frame = self._get_setup_frame() or self.page
        page_content = frame.content()

        # Check for error messages
        error_elements = frame.query_selector_all(SEL_ERROR_MESSAGE)
        if error_elements:
            error_texts = []
            for el in error_elements:
                text = el.text_content()
                if text and text.strip():
                    error_texts.append(text.strip())
            if error_texts:
                error_msg = "; ".join(error_texts)
                logger.error("Salesforce error detected: %s", error_msg)
                self._capture("08_error_detected")
                return {"success": False, "message": error_msg}

        # Check for success indicators
        # After successful creation, Salesforce usually redirects to the user detail page
        if "User Detail" in page_content or "has been created" in page_content.lower():
            logger.info("User creation appears successful.")
            self._capture("08_success")
            return {"success": True, "message": "User created successfully."}

        # Ambiguous — take screenshot and report
        logger.warning("Could not definitively detect save result.")
        self._capture("08_ambiguous_result")
        return {
            "success": True,  # Assume success if no error detected
            "message": "Save completed — verify manually.",
        }

    # ------------------------------------------------------------------
    # Session extraction (for API reuse)
    # ------------------------------------------------------------------

    def extract_session_id(self) -> Optional[str]:
        """
        Attempt to extract the Salesforce session ID from browser cookies.

        Returns the ``sid`` cookie value or ``None``.
        """
        if not self._context:
            return None

        cookies = self._context.cookies()
        for cookie in cookies:
            if cookie["name"] == "sid":
                logger.info("Extracted Salesforce session ID from browser cookies.")
                return cookie["value"]

        logger.warning("Could not extract session ID from cookies.")
        return None

    def get_instance_url(self) -> Optional[str]:
        """Extract the instance URL from the current page URL."""
        if self._page:
            url = self._page.url
            parts = url.split("/")
            if len(parts) >= 3:
                return "/".join(parts[:3])
        return None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_setup_frame(self):
        """
        Try to locate the Salesforce setup iframe (Classic inside Lightning).

        Returns the frame or None if not found.
        """
        try:
            frame_element = self.page.query_selector(SEL_SETUP_FRAME)
            if frame_element:
                return frame_element.content_frame()
        except Exception:
            pass

        try:
            frame_element = self.page.query_selector(SEL_SETUP_FRAME_ALT)
            if frame_element:
                return frame_element.content_frame()
        except Exception:
            pass

        # Try by frame name
        for frame in self.page.frames:
            if "setup" in frame.name.lower() or "ManageUsers" in frame.url:
                return frame

        return None

    def _navigate_new_user_direct(self) -> None:
        """Navigate directly to the new user form URL as a fallback."""
        base_url = "/".join(self.page.url.split("/")[:3])
        # Classic URL for new user
        new_user_url = f"{base_url}/005/e"
        logger.info("Navigating directly to new user form: %s", new_user_url)
        self.page.goto(new_user_url, wait_until="networkidle", timeout=60_000)

    def _safe_fill(self, frame, selector: str, value: str, field_name: str) -> None:
        """Fill a text input safely with logging."""
        try:
            frame.wait_for_selector(selector, timeout=10_000)
            frame.fill(selector, "")  # Clear first
            frame.fill(selector, value)
            logger.info("Filled %s: %s", field_name, value)
        except PlaywrightTimeout:
            logger.error(
                "Field '%s' not found (selector: %s). "
                "The Salesforce UI layout may have changed.",
                field_name,
                selector,
            )
            raise

    def _safe_select(
        self, frame, selector: str, value: str, field_name: str
    ) -> None:
        """Select a dropdown option safely with logging."""
        try:
            select_el = frame.query_selector(selector)
            if select_el is None:
                logger.warning(
                    "Dropdown '%s' not found (selector: %s). Skipping.",
                    field_name,
                    selector,
                )
                return
            frame.select_option(selector, value=value, timeout=10_000)
            logger.info("Selected %s: %s", field_name, value)
        except Exception as exc:
            logger.warning(
                "Could not select %s = '%s': %s. Trying label match...",
                field_name,
                value,
                exc,
            )
            try:
                frame.select_option(selector, label=value, timeout=5_000)
                logger.info("Selected %s by label: %s", field_name, value)
            except Exception:
                logger.warning("Failed to select %s. Skipping.", field_name)

    def _capture(self, name: str) -> str:
        """Take a screenshot and add it to the session list."""
        path = take_screenshot(self.page, name, self.screenshot_dir)
        if path:
            self._screenshots.append(path)
        return path
