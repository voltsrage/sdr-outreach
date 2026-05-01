"""
Lead and campaign storage: in-memory and SQLite implementations.

Same interface for both; callers depend on protocol only.
"""

import json
import sqlite3
from datetime import datetime, timezone
from typing import List, Optional, Protocol

from sdr_outreach.models import Campaign, Lead, Touchpoint


class LeadRepository(Protocol):
    """Protocol for lead and campaign storage."""

    def add_lead(
        self,
        email: str,
        name: str,
        company: str,
        notes: Optional[str] = None,
    ) -> Lead: ...
    def get_leads_by_status(self, status: str) -> List[Lead]: ...
    def list_leads(self) -> List[Lead]: ...
    def get_lead(self, lead_id: str) -> Optional[Lead]: ...
    def update_lead_status(self, lead_id: str, status: str) -> None: ...
    def get_lead_history(self, lead_id: str) -> List[Touchpoint]: ...
    def log_activity(
        self, lead_id: str, activity_type: str, payload: dict
    ) -> None: ...
    def add_campaign(
        self,
        name: str,
        product_description: str,
        default_tone: str = "professional",
    ) -> Campaign: ...
    def get_campaign(self, campaign_id: str) -> Optional[Campaign]: ...
    def list_campaigns(self) -> List[Campaign]: ...


class InMemoryLeadRepository:
    """In-memory store for leads and campaigns."""

    def __init__(self) -> None:
        self._leads: dict[str, Lead] = {}
        self._campaigns: dict[str, Campaign] = {}
        self._activities: list[Touchpoint] = []
        self._lead_counter = 0
        self._campaign_counter = 0

    def add_lead(
        self,
        email: str,
        name: str,
        company: str,
        notes: Optional[str] = None,
    ) -> Lead:
        """Create a new lead with status 'new' and return it."""
        self._lead_counter += 1
        lid = f"lead_{self._lead_counter}"
        lead = Lead(
            id=lid,
            email=email,
            name=name,
            company=company,
            status="new",
            notes=notes,
        )
        self._leads[lid] = lead
        return lead

    def get_leads_by_status(self, status: str) -> List[Lead]:
        """Return all leads with the given status."""
        return [lead for lead in self._leads.values() if lead.status == status]

    def get_lead(self, lead_id: str) -> Optional[Lead]:
        """Return the lead with the given id, or None."""
        return self._leads.get(lead_id)

    def list_leads(self) -> List[Lead]:
        """Return all leads in no guaranteed order."""
        return list(self._leads.values())

    def update_lead_status(self, lead_id: str, status: str) -> None:
        """Update the lead's status (e.g. 'new' -> 'contacted')."""
        if lead_id in self._leads:
            old = self._leads[lead_id]
            self._leads[lead_id] = Lead(
                id=old.id,
                email=old.email,
                name=old.name,
                company=old.company,
                status=status,
                notes=old.notes,
            )

    def get_lead_history(self, lead_id: str) -> List[Touchpoint]:
        """Return chronological list of touches for this lead."""
        out = [a for a in self._activities if a.lead_id == lead_id]
        out.sort(key=lambda a: a.created_at)
        return out

    def log_activity(
        self, lead_id: str, activity_type: str, payload: dict
    ) -> None:
        """Record one touch for the lead with timestamp."""
        created_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        self._activities.append(
            Touchpoint(
                lead_id=lead_id,
                activity_type=activity_type,
                payload=payload,
                created_at=created_at,
            )
        )

    def add_campaign(
        self,
        name: str,
        product_description: str,
        default_tone: str = "professional",
    ) -> Campaign:
        """Create a new campaign and return it."""
        self._campaign_counter += 1
        cid = f"campaign_{self._campaign_counter}"
        campaign = Campaign(
            id=cid,
            name=name,
            product_description=product_description,
            default_tone=default_tone,
        )
        self._campaigns[cid] = campaign
        return campaign

    def get_campaign(self, campaign_id: str) -> Optional[Campaign]:
        """Return the campaign with the given id, or None."""
        return self._campaigns.get(campaign_id)

    def list_campaigns(self) -> List[Campaign]:
        """Return all campaigns in insertion order."""
        return list(self._campaigns.values())


class SQLiteLeadRepository:
    """SQLite-backed store for leads and campaigns; data persists across runs."""

    def __init__(self, db_path: str = "outreach.db") -> None:
        self.db_path = db_path
        self._init_schema()

    def _init_schema(self) -> None:
        """Create campaigns, leads, and activity tables if they do not exist."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS campaigns (id INTEGER PRIMARY KEY "
                "AUTOINCREMENT, name TEXT NOT NULL, product_description TEXT "
                "NOT NULL, default_tone TEXT NOT NULL DEFAULT 'professional')"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS leads (id INTEGER PRIMARY KEY "
                "AUTOINCREMENT, email TEXT NOT NULL, name TEXT NOT NULL, "
                "company TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'new', "
                "notes TEXT)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS activity (id INTEGER PRIMARY KEY "
                "AUTOINCREMENT, lead_id TEXT NOT NULL, activity_type TEXT "
                "NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL)"
            )

    def add_lead(
        self,
        email: str,
        name: str,
        company: str,
        notes: Optional[str] = None,
    ) -> Lead:
        """Create a new lead with status 'new' and return it."""
        with sqlite3.connect(self.db_path) as conn:
            cur = conn.execute(
                "INSERT INTO leads (email, name, company, status, notes) "
                "VALUES (?, ?, ?, 'new', ?)",
                (email, name, company, notes),
            )
            lid = f"lead_{cur.lastrowid}"
        return Lead(
            id=lid,
            email=email,
            name=name,
            company=company,
            status="new",
            notes=notes,
        )

    def get_leads_by_status(self, status: str) -> List[Lead]:
        """Return all leads with the given status."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT id, email, name, company, status, notes FROM leads "
                "WHERE status = ?",
                (status,),
            ).fetchall()
        return [
            Lead(
                id=f"lead_{row['id']}",
                email=row["email"],
                name=row["name"],
                company=row["company"],
                status=row["status"],
                notes=row["notes"],
            )
            for row in rows
        ]

    def get_lead(self, lead_id: str) -> Optional[Lead]:
        """Return the lead with the given id, or None."""
        try:
            raw_id = int(lead_id.replace("lead_", ""))
        except (ValueError, AttributeError):
            return None
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT id, email, name, company, status, notes FROM leads "
                "WHERE id = ?",
                (raw_id,),
            ).fetchone()
        if not row:
            return None
        return Lead(
            id=f"lead_{row['id']}",
            email=row["email"],
            name=row["name"],
            company=row["company"],
            status=row["status"],
            notes=row["notes"],
        )

    def list_leads(self) -> List[Lead]:
        """Return all leads ordered by id."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT id, email, name, company, status, notes FROM leads "
                "ORDER BY id"
            ).fetchall()
        return [
            Lead(
                id=f"lead_{row['id']}",
                email=row["email"],
                name=row["name"],
                company=row["company"],
                status=row["status"],
                notes=row["notes"],
            )
            for row in rows
        ]

    def update_lead_status(self, lead_id: str, status: str) -> None:
        """Update the lead's status (e.g. 'new' -> 'contacted')."""
        try:
            raw_id = int(lead_id.replace("lead_", ""))
        except (ValueError, AttributeError):
            return
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "UPDATE leads SET status = ? WHERE id = ?", (status, raw_id)
            )

    def get_lead_history(self, lead_id: str) -> List[Touchpoint]:
        """Return chronological list of touches for this lead."""
        result: List[Touchpoint] = []
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT lead_id, activity_type, payload, created_at "
                "FROM activity WHERE lead_id = ? ORDER BY created_at ASC",
                (lead_id,),
            ).fetchall()
        for row in rows:
            try:
                payload = json.loads(row["payload"])
            except (json.JSONDecodeError, TypeError):
                payload = {}
            result.append(
                Touchpoint(
                    lead_id=row["lead_id"],
                    activity_type=row["activity_type"],
                    payload=payload,
                    created_at=row["created_at"],
                )
            )
        return result

    def log_activity(
        self, lead_id: str, activity_type: str, payload: dict
    ) -> None:
        """Record one touch for the lead with timestamp."""
        created_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        payload_json = json.dumps(payload)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO activity (lead_id, activity_type, payload, "
                "created_at) VALUES (?, ?, ?, ?)",
                (lead_id, activity_type, payload_json, created_at),
            )

    def add_campaign(
        self,
        name: str,
        product_description: str,
        default_tone: str = "professional",
    ) -> Campaign:
        """Create a new campaign and return it."""
        with sqlite3.connect(self.db_path) as conn:
            cur = conn.execute(
                "INSERT INTO campaigns (name, product_description, "
                "default_tone) VALUES (?, ?, ?)",
                (name, product_description, default_tone),
            )
            cid = f"campaign_{cur.lastrowid}"
        return Campaign(
            id=cid,
            name=name,
            product_description=product_description,
            default_tone=default_tone,
        )

    def get_campaign(self, campaign_id: str) -> Optional[Campaign]:
        """Return the campaign with the given id, or None."""
        try:
            raw_id = int(campaign_id.replace("campaign_", ""))
        except (ValueError, AttributeError):
            return None
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT id, name, product_description, default_tone "
                "FROM campaigns WHERE id = ?",
                (raw_id,),
            ).fetchone()
        if not row:
            return None
        return Campaign(
            id=f"campaign_{row['id']}",
            name=row["name"],
            product_description=row["product_description"],
            default_tone=row["default_tone"],
        )

    def list_campaigns(self) -> List[Campaign]:
        """Return all campaigns ordered by id."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT id, name, product_description, default_tone "
                "FROM campaigns ORDER BY id"
            ).fetchall()
        return [
            Campaign(
                id=f"campaign_{row['id']}",
                name=row["name"],
                product_description=row["product_description"],
                default_tone=row["default_tone"],
            )
            for row in rows
        ]
