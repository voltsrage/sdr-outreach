"""
Contact enrichment: protocol and implementations for recipient title/role.

Used to personalize cold email greetings (e.g. Dear [Title]). Implementations
(e.g. Apollo People Enrichment) can be swapped or disabled when no API key.
"""

from typing import Any, Optional, Protocol


class ContactEnricher(Protocol):
    """Protocol for enriching contact data by name and company."""

    def enrich(self, name: str, company: str) -> dict[str, Any]:
        """
        Return contact context for personalization.

        Keys may include: title, role, linkedin_url.
        On failure or missing data, return empty dict.
        """
        ...


class NoOpContactEnricher:
    """No-op implementation when contact enrichment is disabled (no API key)."""

    def enrich(self, name: str, company: str) -> dict[str, Any]:
        """Return empty context; no API call."""
        return {}


class ApolloContactEnricher:
    """
    Contact enrichment via Apollo.io People Enrichment API (POST /people/match).

    Uses name and organization_name for matching. On API failure or no match,
    returns empty dict. Lazy-imports requests so package loads without it.
    """

    BASE_URL = "https://api.apollo.io/api/v1"

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key
        self._session = None  # Lazy init so requests is only required when used

    def enrich(self, name: str, company: str) -> dict[str, Any]:
        """
        Enrich by name and company. Returns dict with title, role, linkedin_url.

        Uses title for both title and role; Apollo does not expose a separate
        role field. On failure or no person in response, returns empty dict.
        """
        name_clean = (name or "").strip()
        company_clean = (company or "").strip()
        if not name_clean or not company_clean:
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
            resp = self._session.post(
                f"{self.BASE_URL}/people/match",
                params={"name": name_clean, "organization_name": company_clean},
                timeout=10,
            )
            resp.raise_for_status()
            data = resp.json()
        except (requests.RequestException, ValueError, KeyError):
            return {}
        person = data.get("person")
        if not person or not isinstance(person, dict):
            return {}
        title = (person.get("title") or "").strip()
        linkedin_url = (person.get("linkedin_url") or "").strip()
        return {
            "title": title,
            "role": title,  # Apollo uses title; use same for role
            "linkedin_url": linkedin_url,
        }
