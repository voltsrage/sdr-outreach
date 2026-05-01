"""Orchestrator: coordinate generator, repo, and client for one outreach step."""

from datetime import datetime, timezone
from typing import Callable, Optional

from sdr_outreach.company_lookup import CompanyLookup, domain_for_lead
from sdr_outreach.contact_enricher import ContactEnricher
from sdr_outreach.delivery import EmailClient
from sdr_outreach.email_brain import EmailGenerator
from sdr_outreach.models import Campaign, Lead
from sdr_outreach.repository import LeadRepository
from sdr_outreach.website_summarizer import WebsiteSummarizer, url_for_lead


class SalesOrchestrator:
    """Run one step of outbound: get leads, generate emails, send, update status."""

    def __init__(
        self,
        email_generator: EmailGenerator,
        lead_repo: LeadRepository,
        email_client: EmailClient,
        campaign: Campaign,
        sender_name: Optional[str] = None,
        sender_position: Optional[str] = None,
        sender_company: Optional[str] = None,
        sender_contact: Optional[str] = None,
        company_lookup: Optional[CompanyLookup] = None,
        contact_enricher: Optional[ContactEnricher] = None,
        website_summarizer: Optional[WebsiteSummarizer] = None,
        html_converter: Optional[Callable[[str], str]] = None,
        guardrail_check: Optional[Callable[[str], object]] = None,
    ) -> None:
        """Inject dependencies so they can be swapped or mocked (DI)."""
        self.email_generator = email_generator
        self.lead_repo = lead_repo
        self.email_client = email_client
        self.campaign = campaign
        self.sender_name = sender_name
        self.sender_position = sender_position
        self.sender_company = sender_company
        self.sender_contact = sender_contact
        self.company_lookup = company_lookup
        self.contact_enricher = contact_enricher
        self.website_summarizer = website_summarizer
        self.html_converter = html_converter
        self.guardrail_check = guardrail_check

    def run_step(
        self,
        status_to_target: str = "new",
        dry_run: bool = False,
        guardrail_message: Optional[str] = None,
    ) -> dict:
        """
        Run one step for all leads with the given status (default: 'new').

        For each lead: generate email from campaign, optionally send, mark
        contacted on success. Returns summary dict with generated, sent, failed.
        When guardrail_check and guardrail_message are set and the guardrail
        trips, returns generated=0, sent=0, failed=0 and blocked_by_guardrail=True.
        """
        if self.guardrail_check and guardrail_message and (guardrail_message or "").strip():
            result = self.guardrail_check(guardrail_message.strip())
            if getattr(result, "is_name_in_message", False):
                return {
                    "generated": 0,
                    "sent": 0,
                    "failed": 0,
                    "blocked_by_guardrail": True,
                }
        leads = self.lead_repo.get_leads_by_status(status_to_target)
        sent = 0
        failed = 0
        generated = 0
        for lead in leads:
            generated += 1
            company_context = {}
            if self.company_lookup:
                domain = domain_for_lead(lead.email, None)
                company_context = self.company_lookup.lookup(
                    lead.company, domain
                )
            enrichment = {}
            if self.contact_enricher:
                enrichment = self.contact_enricher.enrich(lead.name, lead.company)
            website_summary = ""
            if self.website_summarizer:
                url = url_for_lead(lead.email, None)
                if url:
                    website_summary = self.website_summarizer.summarize(url) or ""
            previous_touches = self.lead_repo.get_lead_history(lead.id)
            email = self.email_generator.generate(
                lead_name=lead.name,
                company_name=lead.company,
                product_description=self.campaign.product_description,
                tone=self.campaign.default_tone,
                sender_name=self.sender_name,
                sender_position=self.sender_position,
                sender_company=self.sender_company,
                sender_contact=self.sender_contact,
                company_context=company_context or None,
                recipient_title=enrichment.get("title") or None,
                recipient_role=enrichment.get("role") or None,
                recipient_linkedin=enrichment.get("linkedin_url") or None,
                website_summary=website_summary or None,
                previous_touches=previous_touches or None,
            )
            success = True
            if not dry_run:
                html_body = None
                if self.html_converter and email.body:
                    html_body = self.html_converter(email.body)
                success = self.email_client.send(
                    to=lead.email,
                    subject=email.subject,
                    body=email.body,
                    html_body=html_body,
                )
            if success:
                sent += 1
                self.lead_repo.update_lead_status(lead.id, "contacted")
                ts = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
                self.lead_repo.log_activity(
                    lead.id,
                    "email_sent",
                    {
                        "subject": email.subject,
                        "body_snippet": (email.body or "")[:200],
                        "date": ts,
                    },
                )
            else:
                failed += 1
        return {
            "generated": generated,
            "sent": sent,
            "failed": failed,
            "blocked_by_guardrail": False,
        }
