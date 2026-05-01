"""
Website summarizer: fetch company URL and summarize for email personalization.

Protocol and implementations; URL derived from lead email domain when no
explicit URL is provided. Uses existing OpenAI for summarization.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Optional, Protocol

if TYPE_CHECKING:
    from openai import OpenAI

from sdr_outreach.company_lookup import domain_for_lead


class WebsiteSummarizer(Protocol):
    """Protocol for summarizing a company website at a given URL."""

    def summarize(self, url: str) -> str:
        """
        Return plain-text summary (2–3 sentences) for sales personalization.

        On failure (fetch error, timeout, non-200), return empty string.
        """
        ...


def url_for_lead(
    lead_email: Optional[str],
    explicit_url: Optional[str],
) -> Optional[str]:
    """
    Return URL to use for website summarization.

    If explicit_url is non-empty, normalize and return it (add https if no scheme).
    Else derive from lead email domain: https://{domain}.
    """
    if explicit_url and explicit_url.strip():
        u = explicit_url.strip()
        if not u.startswith(("http://", "https://")):
            u = "https://" + u
        return u
    domain = domain_for_lead(lead_email, None)
    if not domain or not domain.strip():
        return None
    d = domain.strip().lower()
    d = re.sub(r"^(www\.|https?://)", "", d).split("/")[0]
    if not d:
        return None
    return "https://" + d


def _strip_html(html: str) -> str:
    """Simple strip of HTML tags and collapse whitespace."""
    text = re.sub(r"<script[^>]*>.*?</script>", " ", html, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<style[^>]*>.*?</style>", " ", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


class NoOpWebsiteSummarizer:
    """Always returns empty string; used when summarizer is disabled."""

    def summarize(self, url: str) -> str:
        return ""


class LLMWebsiteSummarizer:
    """
    Fetch URL, extract text, summarize via OpenAI in 2–3 sentences.

    Uses requests for fetch (lazy import). On any failure returns "".
    """

    def __init__(self, openai_client: OpenAI, model: str = "gpt-4o-mini") -> None:
        self._client = openai_client
        self._model = model
        self._session = None
        self._max_text_chars = 3000

    def _get_session(self):
        if self._session is None:
            import requests
            self._session = requests.Session()
        return self._session

    def summarize(self, url: str) -> str:
        if not url or not url.strip():
            return ""
        try:
            session = self._get_session()
            resp = session.get(
                url,
                timeout=10,
                headers={"User-Agent": "SDR-Outreach/1.0 (sales personalization)"},
            )
            resp.raise_for_status()
            html = resp.text
        except Exception:
            return ""
        text = _strip_html(html)
        if not text or len(text) < 50:
            return ""
        text = text[: self._max_text_chars]
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {
                        "role": "user",
                        "content": (
                            "Summarize the following company website text in 2–3 "
                            "sentences for sales personalization. Focus on what the "
                            "company does and any differentiators. Output only the "
                            "summary, no preamble.\n\n" + text
                        ),
                    }
                ],
            )
            summary = (response.choices[0].message.content or "").strip()
            return summary if summary else ""
        except Exception:
            return ""
