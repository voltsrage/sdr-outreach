"""
Company lookup: protocol and implementations for enriching lead context.

Used to personalize cold emails with company summary, industry, size,
and optional recent news. Implementations (e.g. Apollo) can be swapped
or disabled when no API key is set.
"""

import re
from typing import Any, Optional, Protocol


class CompanyLookup(Protocol):
    """Protocol for looking up company data by name and/or domain."""

    def lookup(
        self,
        company_name: str,
        domain: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Return company context for personalization.

        Keys may include: summary, industry, size, recent_news.
        On failure or missing data, return empty dict.
        """
        ...


def _domain_from_email(email: str) -> Optional[str]:
    """Extract domain from email (e.g. john@acme.com -> acme.com)."""
    if not email or "@" not in email:
        return None
    part = email.strip().rsplit("@", 1)[-1]
    return part.lower() if part else None


def domain_for_lead(email: Optional[str], explicit_domain: Optional[str]) -> Optional[str]:
    """
    Prefer explicit domain; otherwise derive from lead email.

    Use in orchestrator to pass domain into CompanyLookup.lookup().
    """
    if explicit_domain and explicit_domain.strip():
        return explicit_domain.strip().lower()
    if email:
        return _domain_from_email(email)
    return None


class NoOpCompanyLookup:
    """No-op implementation when company lookup is disabled (no API key)."""

    def lookup(
        self,
        company_name: str,
        domain: Optional[str] = None,
    ) -> dict[str, Any]:
        """Return empty context; no API call."""
        return {}


class ApolloCompanyLookup:
    """
    Company lookup via Apollo.io Organization Enrichment API.

    Requires domain for enrichment; uses COMPANY_LOOKUP_API_KEY.
    On API failure or missing domain, returns empty dict.
    """

    BASE_URL = "https://api.apollo.io/api/v1"

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key
        self._session = None  # Lazy init so requests is only required when used

    def lookup(
        self,
        company_name: str,
        domain: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Enrich by domain. If domain is None or empty, return empty dict.

        Maps Apollo response to: summary, industry, size, recent_news.
        """
        if not domain or not domain.strip():
            return {}
        domain_clean = domain.strip().lower()
        domain_clean = re.sub(r"^(www\.|https?://)", "", domain_clean).split("/")[0]
        if not domain_clean:
            return {}
        try:
            import requests
        except ImportError:
            return {}
        if self._session is None:
            self._session = requests.Session()
            self._session.headers["x-api-key"] = self._api_key
            self._session.headers["Content-Type"] = "application/json"
        try:
            resp = self._session.get(
                f"{self.BASE_URL}/organizations/enrich",
                params={"domain": domain_clean},
                timeout=10,
            )
            resp.raise_for_status()
            data = resp.json()
        except (requests.RequestException, ValueError, KeyError):
            return {}
        org = data.get("organization")
        if not org or not isinstance(org, dict):
            return {}
        summary = org.get("short_description") or org.get("seo_description") or ""
        industry = org.get("industry") or ""
        if not industry and org.get("industries"):
            industry = (
                org["industries"][0]
                if isinstance(org["industries"], list) and org["industries"]
                else ""
            )
        emp = org.get("estimated_num_employees")
        size = str(emp) if emp is not None else ""
        recent_news = self._format_recent_news(org)
        return {
            "summary": (summary or "").strip(),
            "industry": (industry or "").strip(),
            "size": size.strip(),
            "recent_news": recent_news,
        }

    def _format_recent_news(self, org: dict[str, Any]) -> str:
        """Format funding or other recent news from Apollo org payload."""
        parts = []
        stage = org.get("latest_funding_stage")
        if stage:
            parts.append(f"Latest funding: {stage}")
        funding_date = org.get("latest_funding_round_date")
        if funding_date and isinstance(funding_date, str):
            parts.append(funding_date[:10])
        events = org.get("funding_events") or []
        if isinstance(events, list) and events:
            ev = events[0]
            if isinstance(ev, dict) and ev.get("type"):
                parts.append(f"Recent: {ev.get('type', '')} - {ev.get('amount', '')}")
        return " | ".join(parts) if parts else ""
