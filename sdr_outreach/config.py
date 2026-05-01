"""Load configuration from environment; no hardcoded secrets."""

import os
from typing import Optional

from dotenv import load_dotenv

load_dotenv(override=True)

OPENAI_API_KEY: Optional[str] = os.environ.get("OPENAI_API_KEY")
SENDGRID_API_KEY: Optional[str] = os.environ.get("SENDGRID_API_KEY")
SENDER_EMAIL: str = os.environ.get("SENDER_EMAIL", "")
DEFAULT_RECIPIENT: str = os.environ.get("DEFAULT_RECIPIENT", "")
OUTREACH_DB_PATH: str = os.environ.get("OUTREACH_DB_PATH", "outreach.db")
SENDER_NAME: str = os.environ.get("SENDER_NAME", "")
SENDER_POSITION: str = os.environ.get("SENDER_POSITION", "")
SENDER_COMPANY: str = os.environ.get("SENDER_COMPANY", "")
SENDER_CONTACT: str = os.environ.get("SENDER_CONTACT", "")

# Company lookup (e.g. Apollo); optional — if not set, skip lookup.
COMPANY_LOOKUP_API_KEY: Optional[str] = os.environ.get("COMPANY_LOOKUP_API_KEY")
COMPANY_LOOKUP_PROVIDER: str = os.environ.get(
    "COMPANY_LOOKUP_PROVIDER", "apollo"
).lower()

# Contact enrichment (e.g. Apollo people); optional — if not set, skip.
ENRICHMENT_API_KEY: Optional[str] = os.environ.get("ENRICHMENT_API_KEY")
ENRICHMENT_PROVIDER: str = os.environ.get(
    "ENRICHMENT_PROVIDER", "apollo"
).lower()

# Website summarizer: optional — when enabled, fetch company URL and summarize for prompt.
WEBSITE_SUMMARY_ENABLED: bool = (
    os.environ.get("WEBSITE_SUMMARY_ENABLED", "").strip().lower()
    in ("1", "true", "yes")
)

# Send emails as HTML (convert body via LLM). When False, send plain text only.
SEND_HTML_EMAILS: bool = (
    os.environ.get("SEND_HTML_EMAILS", "true").strip().lower()
    not in ("0", "false", "no")
)

# When True, block preview/send/run if campaign/notes contain a personal name in instructions.
GUARDRAIL_NAME_CHECK_ENABLED: bool = (
    os.environ.get("GUARDRAIL_NAME_CHECK_ENABLED", "").strip().lower()
    in ("1", "true", "yes")
)

# Optional TTL for enrichment cache (company + contact); None = never expire.
_env_ttl = os.environ.get("ENRICHMENT_CACHE_TTL_DAYS")
ENRICHMENT_CACHE_TTL_DAYS: Optional[int] = None
if _env_ttl is not None:
    try:
        ENRICHMENT_CACHE_TTL_DAYS = int(_env_ttl)
    except ValueError:
        pass


def check_config() -> tuple[bool, str]:
    """
    Check required env for generation and sending.

    Returns (openai_ok, message). openai_ok True if OPENAI_API_KEY set.
    Message describes OpenAI and SendGrid/sender status.
    """
    openai_ok = bool(OPENAI_API_KEY)
    send_ok = bool(SENDGRID_API_KEY and SENDER_EMAIL)
    parts = []
    if not openai_ok:
        parts.append("OpenAI: missing (set OPENAI_API_KEY to generate emails).")
    else:
        parts.append("OpenAI: configured.")
    if not send_ok:
        parts.append(
            "Send: dry-run only (set SENDGRID_API_KEY and SENDER_EMAIL to send)."
        )
    else:
        parts.append("Send: configured.")
    return openai_ok, " ".join(parts)
