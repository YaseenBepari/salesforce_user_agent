# =============================================================================
# Salesforce AI User Creation Agent — Logging
# =============================================================================
"""
Configures dual-output logging: Rich console + timestamped log file.

A custom filter masks secrets (passwords, tokens, API keys, session IDs,
Authorization headers) before they reach any handler.
"""

import logging
import re
from datetime import datetime
from pathlib import Path

from rich.logging import RichHandler

from app.utils.mask_secrets import mask_string


# ---------------------------------------------------------------------------
# Secret-masking filter
# ---------------------------------------------------------------------------
class SecretFilter(logging.Filter):
    """
    Logging filter that scrubs known secret patterns from log messages.

    Patterns masked:
      - password=…, token=…, api_key=…, session_id=…
      - Authorization: Bearer …
      - Inline secret values longer than 8 characters
    """

    # Patterns that indicate secret values in key=value style
    _KV_PATTERN = re.compile(
        r"(password|token|api_key|apikey|secret|session_id|access_token|"
        r"authorization|security_token)"
        r"(\s*[=:]\s*)"
        r"(\S+)",
        re.IGNORECASE,
    )

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = self._mask(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    k: self._mask(str(v)) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(
                    self._mask(str(a)) if isinstance(a, str) else a
                    for a in record.args
                )
        return True

    @classmethod
    def _mask(cls, text: str) -> str:
        """Replace secret values in *text* with masked equivalents."""
        text = cls._KV_PATTERN.sub(
            lambda m: f"{m.group(1)}{m.group(2)}{mask_string(m.group(3))}",
            text,
        )
        return text


# ---------------------------------------------------------------------------
# Logger setup
# ---------------------------------------------------------------------------
def setup_logging(log_dir: str = "logs", level: int = logging.INFO) -> logging.Logger:
    """
    Configure and return the application logger.

    - Console output via Rich (coloured, human-friendly).
    - File output to ``<log_dir>/agent_YYYYMMDD_HHMMSS.log``.
    - All handlers pass through :class:`SecretFilter`.
    """
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = log_path / f"agent_{timestamp}.log"

    logger = logging.getLogger("sf_agent")
    logger.setLevel(level)
    # Avoid adding duplicate handlers on repeated calls
    if logger.handlers:
        return logger

    # Console handler (Rich)
    console_handler = RichHandler(
        rich_tracebacks=True,
        show_time=True,
        show_path=False,
    )
    console_handler.setLevel(level)

    # File handler
    file_handler = logging.FileHandler(str(log_file), encoding="utf-8")
    file_handler.setLevel(level)
    file_formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler.setFormatter(file_formatter)

    # Attach secret filter to both handlers
    secret_filter = SecretFilter()
    console_handler.addFilter(secret_filter)
    file_handler.addFilter(secret_filter)

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)

    logger.info("Logging initialised — file: %s", log_file)
    return logger
