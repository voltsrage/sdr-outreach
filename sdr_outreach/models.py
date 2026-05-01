"""Data models for leads, campaigns, and generated email content."""

from dataclasses import dataclass
from typing import Optional

from pydantic import BaseModel, Field


class GeneratedEmailSchema(BaseModel):
    """Structured LLM output for cold email: subject and body."""

    subject: str = Field(..., min_length=1, max_length=500)
    body: str = Field(..., min_length=1, max_length=10000)


@dataclass
class Lead:
    """A contact to be emailed: id, contact info, company, status, optional notes."""

    id: str
    email: str
    name: str
    company: str
    status: str  # "new" | "contacted" | "replied" | "unsubscribed"
    notes: Optional[str] = None


@dataclass
class Campaign:
    """A campaign: id, name, product description, and default tone for emails."""

    id: str
    name: str
    product_description: str
    default_tone: str = "professional"


@dataclass
class SequenceStep:
    """
    One step in a sequence: campaign, index, delay, optional prompt override.

    E.g. follow-up vs initial.
    """

    campaign_id: str
    step_index: int
    delay_days: int = 0
    prompt_override: Optional[str] = None


@dataclass
class GeneratedEmail:
    """A generated cold email: subject line and body text."""

    subject: str
    body: str


@dataclass
class Touchpoint:
    """One recorded touch with a lead: type, payload, and timestamp."""

    lead_id: str
    activity_type: str  # e.g. "email_sent", "replied", "email_opened"
    payload: dict  # e.g. {"subject": "...", "date": "..."}
    created_at: str  # ISO 8601
