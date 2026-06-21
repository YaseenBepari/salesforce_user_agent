# Salesforce AI User Creation Agent

> AI-powered Salesforce user provisioning automation with human-in-the-loop approval, Permission Set cloning, Territory cloning, and Claude AI reasoning.

---

## Table of Contents

1. [Overview](#overview)
2. [Architecture](#architecture)
3. [Setup Instructions](#setup-instructions)
4. [Configuration (.env)](#configuration-env)
5. [Install Commands](#install-commands)
6. [Run Commands](#run-commands)
7. [Example CLI Flow](#example-cli-flow)
8. [Salesforce UI Automation](#salesforce-ui-automation)
9. [Permission Set Cloning](#permission-set-cloning)
10. [Territory Cloning](#territory-cloning)
11. [Claude AI Integration](#claude-ai-integration)
12. [Security Notes](#security-notes)
13. [Secret Rotation Guidance](#secret-rotation-guidance)
14. [Troubleshooting](#troubleshooting)
15. [Customizing Selectors](#customizing-selectors)
16. [Adding More Orgs](#adding-more-orgs)
17. [Extending for Bulk User Creation](#extending-for-bulk-user-creation)
18. [Dry-Run Mode](#dry-run-mode)
19. [Final Output Format](#final-output-format)

---

## Overview

This agent automates the complete Salesforce user creation workflow:

1. **Interactive CLI** — Select an org, enter reference user and new user details.
2. **AI-Powered Review** — Claude reviews the plan and explains risks.
3. **Browser Automation** — Playwright logs into Salesforce and fills the New User form.
4. **Human Approval** — Screenshots and summaries before any mutation.
5. **API-Driven Cloning** — Permission Sets and Territories cloned via Salesforce REST API.
6. **AI Summary** — Claude produces a final human-readable summary.

### Key Features

- **4 configurable Salesforce orgs** (BSTEST1, BSTSITF, UAT, PROD)
- **Profile and Role cloning** from a reference user
- **Permission Set cloning** with duplicate detection
- **Territory cloning** with duplicate detection
- **Password notification** checkbox support
- **Dry-run mode** for safe testing
- **MFA/Captcha pause** for human completion
- **Comprehensive error handling** (27+ error scenarios)
- **Secret masking** in all logs
- **Safe SOQL** with injection prevention

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                      main.py                            │
│                   (Entry Point)                         │
└─────────────────────┬───────────────────────────────────┘
                      │
┌─────────────────────▼───────────────────────────────────┐
│               user_creation_flow.py                     │
│              (Master Orchestrator)                       │
│                                                         │
│  Step 1:  CLI Inputs (cli.py)                          │
│  Step 2:  Validation (validators.py)                   │
│  Step 3:  AI Plan Review (ai_agent.py → claude_client) │
│  Step 4:  Browser Login (salesforce_ui.py → Playwright)│
│  Step 5:  API Auth (salesforce_auth.py)                │
│  Step 6:  Ref User Query (salesforce_user_queries.py)  │
│  Step 7:  Duplicate Check                               │
│  Step 8:  UI Form Fill                                  │
│  Step 9:  Human Approval (human_approval.py)           │
│  Step 10: Save User                                     │
│  Step 11: New User Query                                │
│  Step 12: Permission Clone (permission_clone.py)       │
│  Step 13: Territory Clone (territory_clone.py)         │
│  Step 14: AI Summary                                    │
│  Step 15: Final Result (result_formatter.py)           │
└─────────────────────────────────────────────────────────┘
         │              │              │
    ┌────▼────┐   ┌────▼────┐   ┌────▼────┐
    │Playwright│   │SF REST  │   │Claude   │
    │Chromium  │   │API/SOQL │   │AI API   │
    └─────────┘   └─────────┘   └─────────┘
```

### Project Structure

```
salesforce_user_agent/
├── main.py                          # Entry point
├── requirements.txt                 # Python dependencies
├── .env.example                     # Environment variable template
├── README.md                        # This file
├── examples/
│   └── new_user.example.json       # Example input
├── screenshots/                     # Auto-created, stores screenshots
├── logs/                            # Auto-created, stores log files
└── app/
    ├── __init__.py
    ├── config.py                    # Environment/org config loader
    ├── models.py                    # Pydantic data models
    ├── cli.py                       # Interactive CLI interface
    ├── logger.py                    # Logging with secret masking
    ├── claude_client.py             # Claude API HTTP client
    ├── ai_agent.py                  # AI reasoning layer
    ├── validators.py                # Input validation
    ├── human_approval.py            # Human-in-the-loop approvals
    ├── salesforce_api.py            # Salesforce REST API client
    ├── salesforce_auth.py           # OAuth2 authentication
    ├── soql_templates.py            # Predefined SOQL queries
    ├── salesforce_user_queries.py   # User query helpers
    ├── salesforce_ui.py             # Playwright UI automation
    ├── user_creation_flow.py        # Master orchestrator
    ├── permission_clone.py          # Permission Set cloning
    ├── territory_clone.py           # Territory cloning
    ├── result_formatter.py          # Final result JSON formatter
    └── utils/
        ├── __init__.py
        ├── mask_secrets.py          # Secret masking utilities
        ├── retry.py                 # Retry decorators (tenacity)
        ├── safe_soql.py             # SOQL injection prevention
        └── screenshots.py           # Screenshot capture helpers
```

---

## Setup Instructions

### Prerequisites

- Python 3.11 or higher
- A Salesforce org with Setup access
- Claude API key (optional — AI features are skipped if not configured)

### Step-by-Step Setup

1. **Clone or download the project:**

   ```bash
   cd salesforce_user_agent
   ```

2. **Create a virtual environment:**

   ```bash
   python -m venv .venv
   ```

3. **Activate the virtual environment:**

   Windows:
   ```bash
   .venv\Scripts\activate
   ```

   macOS/Linux:
   ```bash
   source .venv/bin/activate
   ```

4. **Install dependencies:**

   ```bash
   pip install -r requirements.txt
   ```

5. **Install Playwright Chromium:**

   ```bash
   python -m playwright install chromium
   ```

6. **Configure environment variables:**

   ```bash
   copy .env.example .env
   ```

   Edit `.env` and fill in your actual credentials.

---

## Configuration (.env)

Copy `.env.example` to `.env` and configure:

| Variable | Description |
|----------|-------------|
| `CLAUDE_API_KEY` | Claude API key for AI features |
| `CLAUDE_BASE_URL` | Claude-compatible gateway URL |
| `CLAUDE_MODEL` | Claude model name |
| `SF_API_VERSION` | Salesforce API version (e.g. `60.0`) |
| `SF_ORG_N_NAME` | Org display name |
| `SF_ORG_N_LOGIN_URL` | Salesforce login URL |
| `SF_ORG_N_ALLOWED_DOMAIN` | Domain marker for validation |
| `SF_ORG_N_USERNAME` | Salesforce username |
| `SF_ORG_N_PASSWORD` | Salesforce password |
| `SF_ORG_N_SECURITY_TOKEN` | Security token (optional) |
| `HEADLESS` | Run browser headless (`true`/`false`) |
| `DRY_RUN` | Default dry-run mode |
| `SCREENSHOT_DIR` | Screenshot directory |
| `LOG_DIR` | Log directory |

---

## Install Commands

```bash
# Create virtual environment
python -m venv .venv

# Activate (Windows)
.venv\Scripts\activate

# Activate (macOS/Linux)
source .venv/bin/activate

# Install Python dependencies
pip install -r requirements.txt

# Install Playwright Chromium browser
python -m playwright install chromium
```

---

## Run Commands

### Normal Mode

```bash
python main.py
```

### Dry-Run Mode

```bash
python main.py --dry-run
```

In dry-run mode:
- Input is validated
- Reference user is queried
- Claude reviews the plan
- Form may be filled (but Save is never clicked)
- No user is created
- No Permission Sets are assigned
- No Territories are assigned
- Final result shows what **would** have happened

---

## Example CLI Flow

```
╭─────────────────────────────────────────────────╮
│   Salesforce AI User Creation Agent             │
│   Automated user provisioning with AI-powered   │
│   reasoning                                     │
╰─────────────────────────────────────────────────╯

Select Salesforce org:
  1.  BSTEST1    https://test.salesforce.com
  2.  BSTSITF    https://test.salesforce.com
  3.  UAT        https://test.salesforce.com
  4.  PROD       https://login.salesforce.com

Enter choice (number or name): 1
  → Selected: BSTEST1

Enter user details:

  Reference user username: reference.user@company.com.bstest1
  New user first name: Jane
  New user last name: Smith
  New user email: jane.smith@company.com
  New user username: jane.smith@company.com.bstest1
  Alias (max 8 chars): jsmith
  Community nickname:
  Dry run? [y/N]: n

  ✓ All inputs validated.

╭── AI Action Plan ──────────────────────────────╮
│ 1. Log in to BSTEST1 Salesforce org            │
│ 2. Query reference user for profile/role        │
│ 3. Navigate to Setup > Users > New User         │
│ 4. Fill form with cloned settings               │
│ 5. Take screenshot for review                   │
│ 6. Save user after human approval               │
│ 7. Clone 8 Permission Sets via API              │
│ 8. Clone 3 Territories via API                  │
╰─────────────────────────────────────────────────╯

  ✓ Reference user found: reference.user@company.com.bstest1
    (Profile: Standard User)
  ✓ Username is available.

⚡ User Creation Approval Required
  Org:                    BSTEST1
  Reference user:         reference.user@company.com.bstest1
  New user:               jane.smith@company.com.bstest1
  Name:                   Jane Smith
  Email:                  jane.smith@company.com
  Profile to clone:       Standard User
  Role to clone:          Sales User
  Password notification:  enabled

  Do you want to create this user? [y/N]: y

  ✓ User created successfully!
  ✓ New user ID: 005xxxxxxxxxxxx

⚡ Permission Set Assignment Approval
  Permission Sets to assign:
    • PS_Sales_Access (Sales Access)
    • PS_Report_Builder (Report Builder)
  Skipped:
    • Standard_User — PermissionSet.IsOwnedByProfile=true

  Continue with Permission Set assignments? [Y/n]: y
  ✓ Permission Sets: 2 copied, 1 skipped, 0 failed

⚡ Territory Assignment Approval
  Territories to assign:
    • North America
    • EMEA

  Continue with Territory assignments? [Y/n]: y
  ✓ Territories: 2 copied, 0 skipped, 0 failed
```

---

## Salesforce UI Automation

The agent uses **Playwright Chromium** to automate the Salesforce UI:

1. **Login** — Fills username/password and clicks Login
2. **MFA Pause** — If MFA/captcha is detected, the agent pauses and waits for human completion
3. **Navigation** — Goes to `Setup > Users` via direct URL
4. **New User Form** — Fills all fields (name, email, username, alias, profile, role, timezone, locale, etc.)
5. **Password Notification** — Checks the "Generate new password" checkbox if available
6. **Screenshot** — Captures the form before save for review
7. **Save** — Clicks Save after human approval
8. **Result Detection** — Checks for success or error messages

### How It Works Internally

- Salesforce Lightning wraps the classic Setup UI in an iframe
- The agent first tries to find the setup iframe, then falls back to the main page
- If the New User button isn't found, it navigates directly to `/005/e`
- All selectors are defined as constants at the top of `salesforce_ui.py`

---

## Permission Set Cloning

After user creation, the agent clones Permission Sets from the reference user:

1. Queries reference user's Permission Set assignments via SOQL
2. Filters out profile-owned sets (`IsOwnedByProfile = true`)
3. Queries existing assignments for the new user
4. Removes duplicates
5. Shows approval summary to the human
6. Creates assignments via Salesforce REST API (`POST /sobjects/PermissionSetAssignment`)
7. Continues on individual failures — never aborts the batch

---

## Territory Cloning

After Permission Sets, the agent clones Territory assignments:

1. Queries reference user's Territory associations via SOQL
2. Queries existing associations for the new user
3. Removes duplicates
4. Shows approval summary
5. Creates associations via REST API (`POST /sobjects/UserTerritory2Association`)
6. Continues on individual failures

---

## Claude AI Integration

Claude is used as an **advisor-only** AI layer:

| Function | What Claude Does |
|----------|-----------------|
| `review_input_and_plan()` | Reviews input and produces a step-by-step action plan |
| `interpret_salesforce_error()` | Explains Salesforce errors in plain English |
| `summarize_final_result()` | Creates a human-readable summary of the outcome |

### What Claude CANNOT Do

- Execute SOQL queries
- Click browser elements
- Bypass MFA or captcha
- Modify secrets or configuration
- Choose unknown orgs
- Execute arbitrary commands

All Claude interactions use **predefined prompt templates**. Claude only reasons over the context provided to it.

---

## Security Notes

1. **No hardcoded secrets** — All credentials are in `.env`
2. **Secret masking** — Passwords, tokens, API keys, session IDs, and Authorization headers are masked in all logs
3. **MFA compliance** — Agent pauses for human to complete MFA; never bypasses it
4. **SOQL injection prevention** — All SOQL values are escaped and validated
5. **Predefined SOQL only** — No arbitrary queries from user input
6. **Human approval required** — Before creating users, assigning permissions, and territories
7. **Token in memory only** — Access tokens are never written to disk
8. **Safe browser automation** — Predefined selectors and actions only

---

## Secret Rotation Guidance

If any secret was accidentally exposed:

1. **Salesforce password** — Change immediately in Salesforce Setup > My Settings > Change Password
2. **Security token** — Reset in Salesforce Setup > My Settings > Reset Security Token
3. **Claude API key** — Rotate in your Claude API dashboard
4. **Connected App credentials** — Rotate in Salesforce Setup > App Manager
5. Update `.env` with the new values
6. Never commit `.env` to source control

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Login fails | Verify credentials in `.env`. Check if IP is whitelisted. |
| MFA not detected | The agent checks for common MFA text. If your org uses custom MFA, update `mfa_indicators` in `salesforce_ui.py`. |
| Profile not found in dropdown | The profile name must exactly match. Check `Profile.Name` from the reference user query. |
| Role dropdown missing | Some orgs don't display the role field. The agent handles this gracefully. |
| Permission Set assignment fails | Usually a license mismatch. Check that the new user's license supports the Permission Set. |
| Territory assignment fails | Territory management may not be enabled. Check Setup > Territory Management. |
| Save button not found | Salesforce UI may have changed. Update `SEL_SAVE_BUTTON` in `salesforce_ui.py`. |
| Session timeout | The agent retries transient errors. If persistent, increase timeouts. |
| SOQL query fails | Check that the API user has SOQL query permissions and the objects are accessible. |

---

## Customizing Selectors

If the Salesforce UI layout changes, update the selector constants in `app/salesforce_ui.py`:

```python
# Login page
SEL_USERNAME_INPUT = "#username"
SEL_PASSWORD_INPUT = "#password"
SEL_LOGIN_BUTTON = "#Login"

# New User form fields
SEL_FIRST_NAME = "#name_firstName"
SEL_LAST_NAME = "#name_lastName"
SEL_EMAIL = "#Email"
SEL_USERNAME = "#Username"
SEL_ALIAS = "#Alias"
SEL_PROFILE_SELECT = "#Profile"
SEL_ROLE_SELECT = "#UserRole"

# Save button
SEL_SAVE_BUTTON = "input[name='save'], input[value=' Save ']"
```

**Tips:**
- Use browser DevTools (F12) to inspect elements on your Salesforce org
- Prefer `id` and `name` attributes over complex CSS paths
- Test selectors in the browser console first
- The agent falls back to alternative selectors when primary ones fail

---

## Adding More Orgs

To add a new Salesforce org:

1. Add variables to `.env`:

   ```env
   SF_ORG_5_NAME=NEWORG
   SF_ORG_5_LOGIN_URL=https://test.salesforce.com
   SF_ORG_5_ALLOWED_DOMAIN=neworg
   SF_ORG_5_USERNAME=your_username
   SF_ORG_5_PASSWORD=your_password
   SF_ORG_5_SECURITY_TOKEN=optional_token
   ```

2. The agent automatically discovers orgs from `SF_ORG_N_*` environment variables — no code changes needed.

---

## Extending for Bulk User Creation

To support bulk user creation:

1. **Create a JSON input file** with multiple users:

   ```json
   {
     "referenceUsername": "ref.user@company.com",
     "users": [
       {"firstName": "User1", "lastName": "Test", ...},
       {"firstName": "User2", "lastName": "Test", ...}
     ]
   }
   ```

2. **Add a batch mode** to `main.py` that reads the JSON and loops through users.

3. **Reuse the existing flow** — each user goes through the same validation, creation, and cloning steps.

4. **Consider rate limits** — Salesforce API has daily limits. Add delays between batch operations.

5. **For large batches**, consider using the Salesforce Bulk API for Permission Set and Territory assignments.

---

## Dry-Run Mode

Dry-run mode validates the entire workflow without making changes:

```bash
python main.py --dry-run
```

What happens:
- ✅ Inputs are validated
- ✅ Reference user is queried
- ✅ Claude reviews the plan
- ✅ Browser login (optional)
- ✅ Form may be filled
- ❌ Save button is NOT clicked
- ❌ Permission Sets are NOT assigned
- ❌ Territories are NOT assigned
- ✅ Final result shows what WOULD have happened

---

## Final Output Format

```json
{
  "status": "success | failed | needs_human_action | completed_with_warnings",
  "selectedOrg": "BSTEST1",
  "referenceUser": {
    "id": "005xxxxxxxxxxxx",
    "username": "reference.user@example.com",
    "profile": "Standard User",
    "role": "Sales User"
  },
  "createdUser": {
    "id": "005yyyyyyyyyyyy",
    "username": "new.user@example.com",
    "email": "new.user@example.com",
    "passwordResetEmailSent": true
  },
  "permissionSetClone": {
    "status": "completed",
    "totalFound": 5,
    "copied": ["PS_Sales_Access", "PS_Report_Builder"],
    "skipped": [{"name": "Standard_User", "reason": "IsOwnedByProfile=true"}],
    "failed": []
  },
  "territoryClone": {
    "status": "completed",
    "totalFound": 3,
    "copied": ["North America", "EMEA"],
    "skipped": [],
    "failed": []
  },
  "screenshots": ["screenshots/01_login_page_loaded_20260621_141500.png"],
  "logs": [],
  "errors": []
}
```

---

## License

Internal use only. Do not distribute without authorization.
