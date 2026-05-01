"""
SQLite cache for company lookup and contact enrichment.

Stores Apollo responses keyed by domain or (name, company) so repeated
lookups use the DB instead of calling the API. Schema is created on first use.
"""

import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sdr_outreach.company_lookup import CompanyLookup
from sdr_outreach.contact_enricher import ContactEnricher
from sdr_outreach.website_summarizer import WebsiteSummarizer


def _normalize_domain(domain: str) -> str:
    """Normalize domain to match ApolloCompanyLookup key (lower, no www/https)."""
    if not domain or not domain.strip():
        return ""
    d = domain.strip().lower()
    d = re.sub(r"^(www\.|https?://)", "", d).split("/")[0]
    return d.strip()


def _normalize_contact_key(name: str, company: str) -> str:
    """Deterministic cache key for (name, company): strip, collapse spaces, lower."""
    n = " ".join((name or "").split()).lower()
    c = " ".join((company or "").split()).lower()
    return f"{n}|{c}"


def _normalize_url(url: str) -> str:
    """Normalize URL for cache key: lowercase, default https, no fragment."""
    if not url or not url.strip():
        return ""
    u = url.strip().lower()
    u = re.sub(r"#.*$", "", u)
    if not u.startswith(("http://", "https://")):
        u = "https://" + u
    return u


def _init_schema(conn: sqlite3.Connection) -> None:
    """Create cache tables if they do not exist."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS company_lookup_cache ("
        "cache_key TEXT PRIMARY KEY, payload TEXT NOT NULL, fetched_at TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS contact_enrichment_cache ("
        "cache_key TEXT PRIMARY KEY, payload TEXT NOT NULL, fetched_at TEXT NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS website_summary_cache ("
        "cache_key TEXT PRIMARY KEY, payload TEXT NOT NULL, fetched_at TEXT NOT NULL)"
    )


class CompanyLookupCache:
    """
    SQLite-backed cache for company lookup results keyed by domain.

    Optional ttl_days: entries older than this are treated as miss (return None).
    """

    def __init__(self, db_path: str, ttl_days: Optional[int] = None) -> None:
        self._db_path = db_path
        self._ttl_days = ttl_days
        self._schema_done = False

    def _ensure_schema(self) -> None:
        if self._schema_done:
            return
        with sqlite3.connect(self._db_path) as conn:
            _init_schema(conn)
        self._schema_done = True

    def get(self, domain: str) -> Optional[dict[str, Any]]:
        """
        Return cached company context for domain, or None if miss or expired.

        Domain is normalized before lookup.
        """
        key = _normalize_domain(domain)
        if not key:
            return None
        self._ensure_schema()
        with sqlite3.connect(self._db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT payload, fetched_at FROM company_lookup_cache WHERE cache_key = ?",
                (key,),
            ).fetchone()
        if not row:
            return None
        if self._ttl_days is not None:
            try:
                fetched = datetime.fromisoformat(row["fetched_at"])
                if fetched.tzinfo is None:
                    fetched = fetched.replace(tzinfo=timezone.utc)
                if datetime.now(timezone.utc) - fetched > timedelta(days=self._ttl_days):
                    return None
            except (ValueError, TypeError):
                return None
        try:
            return json.loads(row["payload"])
        except (json.JSONDecodeError, TypeError):
            return None

    def set(self, domain: str, data: dict[str, Any]) -> None:
        """Store company context for domain. Overwrites if key exists."""
        key = _normalize_domain(domain)
        if not key:
            return
        self._ensure_schema()
        now = datetime.now(timezone.utc).isoformat()
        payload = json.dumps(data)
        with sqlite3.connect(self._db_path) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO company_lookup_cache "
                "(cache_key, payload, fetched_at) VALUES (?, ?, ?)",
                (key, payload, now),
            )


class ContactEnrichmentCache:
    """
    SQLite-backed cache for contact enrichment results keyed by name|company.

    Optional ttl_days: entries older than this are treated as miss.
    """

    def __init__(self, db_path: str, ttl_days: Optional[int] = None) -> None:
        self._db_path = db_path
        self._ttl_days = ttl_days
        self._schema_done = False

    def _ensure_schema(self) -> None:
        if self._schema_done:
            return
        with sqlite3.connect(self._db_path) as conn:
            _init_schema(conn)
        self._schema_done = True

    def get(self, name: str, company: str) -> Optional[dict[str, Any]]:
        """
        Return cached contact context for (name, company), or None if miss/expired.
        """
        key = _normalize_contact_key(name, company)
        if not key or key == "|":
            return None
        self._ensure_schema()
        with sqlite3.connect(self._db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT payload, fetched_at FROM contact_enrichment_cache "
                "WHERE cache_key = ?",
                (key,),
            ).fetchone()
        if not row:
            return None
        if self._ttl_days is not None:
            try:
                fetched = datetime.fromisoformat(row["fetched_at"])
                if fetched.tzinfo is None:
                    fetched = fetched.replace(tzinfo=timezone.utc)
                if datetime.now(timezone.utc) - fetched > timedelta(days=self._ttl_days):
                    return None
            except (ValueError, TypeError):
                return None
        try:
            return json.loads(row["payload"])
        except (json.JSONDecodeError, TypeError):
            return None

    def set(self, name: str, company: str, data: dict[str, Any]) -> None:
        """Store contact context for (name, company). Overwrites if key exists."""
        key = _normalize_contact_key(name, company)
        if not key or key == "|":
            return
        self._ensure_schema()
        now = datetime.now(timezone.utc).isoformat()
        payload = json.dumps(data)
        with sqlite3.connect(self._db_path) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO contact_enrichment_cache "
                "(cache_key, payload, fetched_at) VALUES (?, ?, ?)",
                (key, payload, now),
            )


class CachedCompanyLookup:
    """
    CompanyLookup that checks SQLite cache before calling the inner implementation.

    Only caches non-empty results. No-op when domain is missing.
    """

    def __init__(self, inner: CompanyLookup, cache: CompanyLookupCache) -> None:
        self._inner = inner
        self._cache = cache

    def lookup(
        self,
        company_name: str,
        domain: Optional[str] = None,
    ) -> dict[str, Any]:
        """Return cached result if available; else call inner and cache on success."""
        if not domain or not domain.strip():
            return self._inner.lookup(company_name, domain)
        key = _normalize_domain(domain)
        if not key:
            return self._inner.lookup(company_name, domain)
        cached = self._cache.get(domain)
        if cached is not None:
            return cached
        result = self._inner.lookup(company_name, domain)
        if result:
            self._cache.set(domain, result)
        return result


class CachedContactEnricher:
    """
    ContactEnricher that checks SQLite cache before calling the inner implementation.

    Only caches non-empty results.
    """

    def __init__(self, inner: ContactEnricher, cache: ContactEnrichmentCache) -> None:
        self._inner = inner
        self._cache = cache

    def enrich(self, name: str, company: str) -> dict[str, Any]:
        """Return cached result if available; else call inner and cache on success."""
        cached = self._cache.get(name, company)
        if cached is not None:
            return cached
        result = self._inner.enrich(name, company)
        if result:
            self._cache.set(name, company, result)
        return result


class WebsiteSummaryCache:
    """
    SQLite-backed cache for website summaries keyed by normalized URL.

    Optional ttl_days: entries older than this are treated as miss (return None).
    Payload is plain text summary string.
    """

    def __init__(self, db_path: str, ttl_days: Optional[int] = None) -> None:
        self._db_path = db_path
        self._ttl_days = ttl_days
        self._schema_done = False

    def _ensure_schema(self) -> None:
        if self._schema_done:
            return
        with sqlite3.connect(self._db_path) as conn:
            _init_schema(conn)
        self._schema_done = True

    def get(self, url: str) -> Optional[str]:
        """Return cached summary for url, or None if miss or expired."""
        key = _normalize_url(url)
        if not key:
            return None
        self._ensure_schema()
        with sqlite3.connect(self._db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT payload, fetched_at FROM website_summary_cache WHERE cache_key = ?",
                (key,),
            ).fetchone()
        if not row:
            return None
        if self._ttl_days is not None:
            try:
                fetched = datetime.fromisoformat(row["fetched_at"])
                if fetched.tzinfo is None:
                    fetched = fetched.replace(tzinfo=timezone.utc)
                if datetime.now(timezone.utc) - fetched > timedelta(days=self._ttl_days):
                    return None
            except (ValueError, TypeError):
                return None
        return row["payload"]

    def set(self, url: str, summary: str) -> None:
        """Store summary for url. Overwrites if key exists."""
        key = _normalize_url(url)
        if not key:
            return
        self._ensure_schema()
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self._db_path) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO website_summary_cache "
                "(cache_key, payload, fetched_at) VALUES (?, ?, ?)",
                (key, summary, now),
            )


class CachedWebsiteSummarizer:
    """
    WebsiteSummarizer that checks SQLite cache before calling the inner implementation.

    Only caches non-empty results.
    """

    def __init__(self, inner: WebsiteSummarizer, cache: WebsiteSummaryCache) -> None:
        self._inner = inner
        self._cache = cache

    def summarize(self, url: str) -> str:
        """Return cached summary if available; else call inner and cache on success."""
        cached = self._cache.get(url)
        if cached is not None:
            return cached
        result = self._inner.summarize(url)
        if result:
            self._cache.set(url, result)
        return result
