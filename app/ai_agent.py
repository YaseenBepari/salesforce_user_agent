# =============================================================================
# Salesforce AI User Creation Agent — AI Agent Layer
# =============================================================================
"""
High-level AI agent functions that use Claude for reasoning.

Claude operates within strict boundaries:
  - It reviews predefined context (never arbitrary SOQL or browser actions).
  - It produces human-readable text (plans, explanations, summaries).
  - It cannot execute commands or modify state.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from app.claude_client import ClaudeClient

logger = logging.getLogger("sf_agent")


# ---------------------------------------------------------------------------
# System prompts (predefined templates — Claude cannot override these)
# ---------------------------------------------------------------------------
_SYSTEM_REVIEW_PLAN = """\
You are an AI assistant helping automate Salesforce user creation.
You are reviewing the input and producing a plain-English action plan.

Rules:
- Do NOT execute any commands.
- Do NOT produce SOQL queries.
- Do NOT suggest clicking arbitrary UI elements.
- Only review the provided context and explain what will happen.
- Flag any risks or potential issues.
- Be concise and professional.
"""

_SYSTEM_INTERPRET_ERROR = """\
You are an AI assistant helping interpret Salesforce errors.
Given the error context below, explain what went wrong in plain English
and suggest a resolution.

Rules:
- Do NOT execute any commands or queries.
- Only interpret the error information provided.
- Be concise and actionable.
"""

_SYSTEM_SUMMARIZE_RESULT = """\
You are an AI assistant summarizing the result of a Salesforce user creation workflow.
Given the JSON result below, produce a clear, human-readable summary.

Rules:
- Do NOT execute any commands.
- Highlight successes, warnings, and failures.
- Be concise and professional.
"""


class AIAgent:
    """
    AI reasoning layer backed by Claude.

    All interactions use predefined prompt templates.
    Claude cannot execute SOQL, control the browser, or modify secrets.
    """

    def __init__(self, client: ClaudeClient):
        self.client = client

    def review_input_and_plan(self, context: dict[str, Any]) -> str:
        """
        Ask Claude to review the input and produce an action plan.

        Parameters
        ----------
        context : dict
            A dictionary containing:
            - ``selected_org``: name of the selected org
            - ``reference_username``: the reference user's username
            - ``new_user``: dict of new user details
            - ``dry_run``: whether dry-run mode is enabled

        Returns
        -------
        str
            Claude's action plan in plain English.
        """
        user_message = (
            "Please review the following Salesforce user creation request and "
            "produce a step-by-step action plan.\n\n"
            f"```json\n{json.dumps(context, indent=2, default=str)}\n```"
        )
        logger.info("Requesting Claude to review input and plan...")
        return self.client.send_message(
            system_prompt=_SYSTEM_REVIEW_PLAN,
            user_message=user_message,
        )

    def interpret_salesforce_error(self, error_context: dict[str, Any]) -> str:
        """
        Ask Claude to interpret a Salesforce error.

        Parameters
        ----------
        error_context : dict
            A dictionary containing:
            - ``error_message``: the raw error text
            - ``step``: which step failed
            - ``additional_info``: any extra context

        Returns
        -------
        str
            Claude's explanation and suggested resolution.
        """
        user_message = (
            "Please interpret the following Salesforce error and suggest a resolution.\n\n"
            f"```json\n{json.dumps(error_context, indent=2, default=str)}\n```"
        )
        logger.info("Requesting Claude to interpret Salesforce error...")
        return self.client.send_message(
            system_prompt=_SYSTEM_INTERPRET_ERROR,
            user_message=user_message,
        )

    def summarize_final_result(self, result: dict[str, Any]) -> str:
        """
        Ask Claude to produce a human-readable summary of the final result.

        Parameters
        ----------
        result : dict
            The final JSON result of the workflow.

        Returns
        -------
        str
            Claude's human-readable summary.
        """
        user_message = (
            "Please summarize the following Salesforce user creation result.\n\n"
            f"```json\n{json.dumps(result, indent=2, default=str)}\n```"
        )
        logger.info("Requesting Claude to summarize final result...")
        return self.client.send_message(
            system_prompt=_SYSTEM_SUMMARIZE_RESULT,
            user_message=user_message,
        )
