"""
Gradio UI for AI SDR Outreach.

Run from 2_openai: python sdr_gradio_app.py
Or from repo root: python 2_openai/sdr_gradio_app.py
Uses .env for API keys; sender/campaign/leads from form or existing DB.
"""

import csv
import sys
from pathlib import Path

# Allow importing sdr_outreach when run from repo root
_app_dir = Path(__file__).resolve().parent
if str(_app_dir) not in sys.path:
    sys.path.insert(0, str(_app_dir))
import io
from typing import Optional

import gradio as gr
from dotenv import load_dotenv
from openai import OpenAI

from sdr_outreach import (
    TONES,
    check_config,
    config,
)
from sdr_outreach.company_lookup import (
    ApolloCompanyLookup,
    NoOpCompanyLookup,
    domain_for_lead,
)
from sdr_outreach.contact_enricher import (
    ApolloContactEnricher,
    NoOpContactEnricher,
)
from sdr_outreach.enrichment_cache import (
    CachedCompanyLookup,
    CachedContactEnricher,
    CachedWebsiteSummarizer,
    CompanyLookupCache,
    ContactEnrichmentCache,
    WebsiteSummaryCache,
)
from sdr_outreach.delivery import SendGridEmailClient
from sdr_outreach.email_brain import EmailGenerator, build_context_snippet
from sdr_outreach.guardrails import check_personal_name_in_message
from sdr_outreach.html_email import text_to_html_body
from sdr_outreach.orchestrator import SalesOrchestrator
from sdr_outreach.repository import SQLiteLeadRepository
from sdr_outreach.website_summarizer import (
    LLMWebsiteSummarizer,
    NoOpWebsiteSummarizer,
    url_for_lead as url_for_lead_website,
)

try:
    import pandas as pd
    _HAS_PANDAS = True
except ImportError:
    _HAS_PANDAS = False

load_dotenv(override=True)

# Single repo instance for the session
_lead_repo: Optional[SQLiteLeadRepository] = None


def _get_repo() -> SQLiteLeadRepository:
    """Lazy-init SQLite repo so DB path from config is used."""
    global _lead_repo
    if _lead_repo is None:
        _lead_repo = SQLiteLeadRepository(db_path=config.OUTREACH_DB_PATH)
    return _lead_repo


def _get_company_lookup():
    """
    Composition root for company lookup: Apollo if key set (with SQLite cache),
    else no-op. Uses COMPANY_LOOKUP_API_KEY and COMPANY_LOOKUP_PROVIDER.
    """
    if config.COMPANY_LOOKUP_API_KEY and config.COMPANY_LOOKUP_PROVIDER == "apollo":
        cache = CompanyLookupCache(
            config.OUTREACH_DB_PATH,
            ttl_days=config.ENRICHMENT_CACHE_TTL_DAYS,
        )
        return CachedCompanyLookup(
            inner=ApolloCompanyLookup(api_key=config.COMPANY_LOOKUP_API_KEY),
            cache=cache,
        )
    return NoOpCompanyLookup()


def get_lead_choices() -> list[tuple[str, str]]:
    """Return (label, lead_id) for 'Select lead for preview' dropdown."""
    repo = _get_repo()
    leads = repo.list_leads()
    return [(f"{lead.name} — {lead.company} ({lead.email})", lead.id) for lead in leads]


def get_lead_for_preview(lead_id: Optional[str]) -> tuple[str, str, str, str]:
    """Return (email, name, company, notes) for the selected lead to fill preview form."""
    if not lead_id or not lead_id.strip():
        return "", "", "", ""
    repo = _get_repo()
    lead = repo.get_lead(lead_id.strip())
    if not lead:
        return "", "", "", ""
    return (
        lead.email or "",
        lead.name or "",
        lead.company or "",
        lead.notes or "",
    )


def get_lead_list(status_filter: str) -> list:
    """
    Return leads table with Title, Industry, LinkedIn from caches.

    status_filter: "new", "contacted", or "all". Returns list of rows (list of
    lists) with columns Email, Name, Company, Title, Industry, Status, LinkedIn.
    """
    repo = _get_repo()
    if status_filter == "all":
        leads = repo.list_leads()
    else:
        leads = repo.get_leads_by_status(status_filter or "new")
    company_cache = CompanyLookupCache(
        config.OUTREACH_DB_PATH,
        ttl_days=config.ENRICHMENT_CACHE_TTL_DAYS,
    )
    contact_cache = ContactEnrichmentCache(
        config.OUTREACH_DB_PATH,
        ttl_days=config.ENRICHMENT_CACHE_TTL_DAYS,
    )
    rows = []
    for lead in leads:
        domain = domain_for_lead(lead.email, None)
        company_data = company_cache.get(domain) if domain else None
        contact_data = contact_cache.get(lead.name, lead.company)
        title = (contact_data.get("title") or "") if contact_data else ""
        industry = (company_data.get("industry") or "") if company_data else ""
        linkedin = (contact_data.get("linkedin_url") or "") if contact_data else ""
        rows.append([
            lead.email,
            lead.name,
            lead.company,
            title,
            industry,
            lead.status,
            linkedin,
        ])
    if _HAS_PANDAS:
        return pd.DataFrame(
            rows,
            columns=[
                "Email", "Name", "Company", "Title", "Industry", "Status",
                "LinkedIn",
            ],
        )
    return rows


def _get_contact_enricher():
    """
    Composition root for contact enrichment: Apollo if key set (with SQLite cache),
    else no-op. Uses ENRICHMENT_API_KEY and ENRICHMENT_PROVIDER.
    """
    if config.ENRICHMENT_API_KEY and config.ENRICHMENT_PROVIDER == "apollo":
        cache = ContactEnrichmentCache(
            config.OUTREACH_DB_PATH,
            ttl_days=config.ENRICHMENT_CACHE_TTL_DAYS,
        )
        return CachedContactEnricher(
            inner=ApolloContactEnricher(api_key=config.ENRICHMENT_API_KEY),
            cache=cache,
        )
    return NoOpContactEnricher()


def _get_website_summarizer():
    """
    Composition root for website summarizer: LLM summarizer with SQLite cache
    when WEBSITE_SUMMARY_ENABLED and OPENAI_API_KEY set, else no-op.
    """
    if config.WEBSITE_SUMMARY_ENABLED and config.OPENAI_API_KEY:
        cache = WebsiteSummaryCache(
            config.OUTREACH_DB_PATH,
            ttl_days=config.ENRICHMENT_CACHE_TTL_DAYS,
        )
        client = OpenAI(api_key=config.OPENAI_API_KEY)
        return CachedWebsiteSummarizer(
            inner=LLMWebsiteSummarizer(client),
            cache=cache,
        )
    return NoOpWebsiteSummarizer()


def _config_status() -> str:
    """Return a short status line for OpenAI and Send."""
    _ok, msg = check_config()
    return msg


def _tone_choices() -> list[tuple[str, str]]:
    """Return (label, value) for Gradio dropdown; value is tone key."""
    labels = {
        "professional": "Professional",
        "concise": "Concise",
        "formal": "Formal",
        "friendly": "Friendly",
        "consultative": "Consultative",
        "direct": "Direct",
        "witty": "Witty",
    }
    return [(labels.get(t, t.title()), t) for t in TONES]


def _campaign_choices() -> list[tuple[str, str]]:
    """Return (name, campaign_id) for dropdown; first option is create new."""
    repo = _get_repo()
    campaigns = repo.list_campaigns()
    choices = [("— Create new campaign —", "")]
    for c in campaigns:
        choices.append((c.name, c.id))
    return choices


def on_campaign_select(campaign_id: str) -> tuple[str, str, str]:
    """
    When user selects existing campaign, fill product description and tone.

    Returns (product_description, tone, _) for the three inputs.
    """
    if not campaign_id:
        return "", "professional", ""
    repo = _get_repo()
    campaign = repo.get_campaign(campaign_id)
    if not campaign:
        return "", "professional", ""
    return (
        campaign.product_description,
        campaign.default_tone,
        campaign.name,
    )


def add_leads_from_csv(csv_text: str) -> str:
    """
    Parse CSV (email, name, company, notes) and add leads to repo.

    Returns user-facing message: count added or error.
    """
    if not (csv_text or csv_text.strip()):
        return "No CSV pasted. Use columns: email, name, company, notes (notes optional)."
    repo = _get_repo()
    reader = csv.reader(io.StringIO(csv_text.strip()))
    rows = list(reader)
    if not rows:
        return "No rows in CSV."
    # First row may be header
    header = rows[0]
    if header and header[0].strip().lower() == "email":
        rows = rows[1:]
    added = 0
    errors = []
    for i, row in enumerate(rows):
        if len(row) < 3:
            errors.append(f"Row {i + 1}: need at least email, name, company.")
            continue
        email, name, company = row[0].strip(), row[1].strip(), row[2].strip()
        notes = row[3].strip() if len(row) > 3 else None
        if not email or not name or not company:
            errors.append(f"Row {i + 1}: email, name, company required.")
            continue
        repo.add_lead(email, name, company, notes=notes or None)
        added += 1
    if errors:
        return f"Added {added} lead(s). Errors: {'; '.join(errors[:5])}"
    return f"Added {added} lead(s)."


def add_single_lead(
    email: str,
    name: str,
    company: str,
    notes: str,
) -> str:
    """Add one lead from the single-lead form."""
    email = (email or "").strip()
    name = (name or "").strip()
    company = (company or "").strip()
    notes = (notes or "").strip() or None
    if not email or not name or not company:
        return "Email, name, and company are required."
    repo = _get_repo()
    repo.add_lead(email, name, company, notes=notes)
    return f"Added lead: {name} ({company})."


def _build_context_md(
    company_context: dict,
    enrichment: dict,
    website_summary: Optional[str] = None,
) -> str:
    """Build markdown for 'Context used' display (company, contact, LinkedIn, website)."""
    lines = ["**Context used:**", ""]
    if company_context and any(company_context.values()):
        parts = []
        if company_context.get("industry"):
            parts.append(f"Industry: {company_context['industry']}")
        if company_context.get("size"):
            parts.append(f"Size: {company_context['size']} employees")
        if company_context.get("summary"):
            s = (company_context["summary"] or "").strip()
            parts.append("Summary: " + (s[:100] + "..." if len(s) > 100 else s))
        if parts:
            lines.append("- **Company:** " + " | ".join(parts))
    if website_summary and website_summary.strip():
        s = website_summary.strip()
        lines.append("- **Website:** " + (s[:200] + "..." if len(s) > 200 else s))
    if enrichment and any(enrichment.values()):
        title = (enrichment.get("title") or "").strip()
        role = (enrichment.get("role") or "").strip()
        if title or role:
            lines.append(f"- **Contact:** {title or role}" + (f" ({role})" if title and role else ""))
        linkedin = (enrichment.get("linkedin_url") or "").strip()
        if linkedin:
            lines.append(f"- **LinkedIn:** [Open LinkedIn]({linkedin})")
    if len(lines) <= 2:
        return "**Context used:** No enrichment data (add lead email or set API keys)."
    return "\n".join(lines)


def preview_generate(
    sender_name: str,
    sender_position: str,
    sender_company: str,
    sender_contact: str,
    product_description: str,
    tone: str,
    lead_email: str,
    lead_name: str,
    lead_company: str,
    campaign_name: str,
    lead_notes: str = "",
) -> tuple[str, str, str]:
    """
    Generate preview email; return (context_md, subject, body) for display and edit.

    On error returns (error_md, "", "").
    """
    if not config.OPENAI_API_KEY:
        return "**Error:** Set OPENAI_API_KEY in .env to generate emails.", "", ""
    product = (product_description or "").strip()
    if not product:
        return "**Error:** Enter a product/offer description.", "", ""
    name = (lead_name or "").strip()
    company = (lead_company or "").strip()
    if not name or not company:
        return "**Error:** Enter lead name and company for preview.", "", ""
    client = OpenAI(api_key=config.OPENAI_API_KEY)
    if config.GUARDRAIL_NAME_CHECK_ENABLED:
        guardrail_message = " ".join(
            filter(None, [
                (campaign_name or "").strip(),
                product,
                (lead_notes or "").strip(),
            ])
        )
        if guardrail_message:
            check = check_personal_name_in_message(
                guardrail_message, openai_client=client
            )
            if check.is_name_in_message:
                return (
                    "**Blocked by guardrail:** The campaign or notes appear to "
                    "contain a personal name in an instruction. Remove it to continue.",
                    "",
                    "",
                )
    company_context = {}
    company_lookup = _get_company_lookup()
    domain = domain_for_lead((lead_email or "").strip() or None, None)
    if company_lookup and (domain or company):
        company_context = company_lookup.lookup(company, domain)
    enrichment = {}
    contact_enricher = _get_contact_enricher()
    if contact_enricher and name and company:
        enrichment = contact_enricher.enrich(name, company)
    website_summary = ""
    website_summarizer = _get_website_summarizer()
    url = url_for_lead_website((lead_email or "").strip() or None, None)
    if website_summarizer and url:
        website_summary = website_summarizer.summarize(url) or ""
    context_md = _build_context_md(company_context, enrichment, website_summary or None)
    generator = EmailGenerator(client)
    sn = (sender_name or "").strip() or None
    sp = (sender_position or "").strip() or None
    sc = (sender_company or "").strip() or None
    scnt = (sender_contact or "").strip() or None
    try:
        result = generator.generate(
            lead_name=name,
            company_name=company,
            product_description=product,
            tone=tone or "professional",
            sender_name=sn,
            sender_position=sp,
            sender_company=sc,
            sender_contact=scnt,
            company_context=company_context or None,
            recipient_title=enrichment.get("title") or None,
            recipient_role=enrichment.get("role") or None,
            recipient_linkedin=enrichment.get("linkedin_url") or None,
            website_summary=website_summary or None,
        )
        return context_md, result.subject, result.body
    except Exception as e:
        return f"**Error generating email:** {e!s}", "", ""


def send_preview_email(
    lead_email: str,
    preview_subject: str,
    preview_body: str,
    sender_email: str,
    campaign_name: str = "",
    product_description: str = "",
    lead_notes: str = "",
) -> str:
    """
    Send the current subject/body to the lead email. Uses SENDGRID_API_KEY.

    Returns success or error message.
    """
    to_addr = (lead_email or "").strip()
    if not to_addr or "@" not in to_addr:
        return "**Error:** Enter a valid lead email to send to."
    subject = (preview_subject or "").strip()
    body = (preview_body or "").strip()
    if not subject or not body:
        return "**Error:** Generate a preview first and ensure subject/body are filled."
    if config.GUARDRAIL_NAME_CHECK_ENABLED:
        guardrail_message = " ".join(
            filter(None, [
                (campaign_name or "").strip(),
                (product_description or "").strip(),
                (lead_notes or "").strip(),
            ])
        )
        if guardrail_message and config.OPENAI_API_KEY:
            openai_client = OpenAI(api_key=config.OPENAI_API_KEY)
            check = check_personal_name_in_message(
                guardrail_message, openai_client=openai_client
            )
            if check.is_name_in_message:
                return (
                    "**Blocked by guardrail:** Campaign or notes appear to "
                    "contain a personal name in an instruction. Remove it to send."
                )
    if not config.SENDGRID_API_KEY or not (config.SENDER_EMAIL or (sender_email or "").strip()):
        return "**Error:** Set SENDGRID_API_KEY and sender email in .env to send."
    email_client = SendGridEmailClient(
        sender_email=(sender_email or config.SENDER_EMAIL).strip() or None
    )
    html_body = None
    if config.SEND_HTML_EMAILS and config.OPENAI_API_KEY:
        try:
            openai_client = OpenAI(api_key=config.OPENAI_API_KEY)
            html_body = text_to_html_body(body, openai_client=openai_client)
        except Exception:
            pass
    success = email_client.send(
        to=to_addr, subject=subject, body=body, html_body=html_body
    )
    if success:
        return "**Sent.** Email delivered to " + to_addr
    return "**Error:** Send failed. Check SENDGRID_API_KEY and sender email."


def run_step(
    sender_email: str,
    sender_name: str,
    sender_position: str,
    sender_company: str,
    sender_contact: str,
    campaign_id: str,
    campaign_name: str,
    product_description: str,
    tone: str,
    dry_run: bool,
) -> str:
    """
    Run one outreach step: generate and optionally send for all 'new' leads.

    Returns summary string (generated, sent, failed) or error message.
    """
    if not config.OPENAI_API_KEY:
        return "Error: Set OPENAI_API_KEY in .env to generate emails."
    repo = _get_repo()
    if campaign_id:
        campaign = repo.get_campaign(campaign_id)
    else:
        name = (campaign_name or "Campaign").strip() or "Campaign"
        product = (product_description or "").strip()
        if not product:
            return "Error: Enter a product/offer description for the campaign."
        campaign = repo.add_campaign(name, product, default_tone=tone or "professional")
    if not campaign:
        return "Error: Could not load or create campaign."
    client = OpenAI(api_key=config.OPENAI_API_KEY)
    generator = EmailGenerator(client)
    email_client = SendGridEmailClient(
        sender_email=(sender_email or config.SENDER_EMAIL).strip() or None
    )
    html_converter = None
    if config.SEND_HTML_EMAILS and config.OPENAI_API_KEY:
        html_converter = lambda b: text_to_html_body(b, openai_client=client)
    guardrail_check = None
    if config.GUARDRAIL_NAME_CHECK_ENABLED:
        guardrail_check = lambda msg: check_personal_name_in_message(
            msg, openai_client=client
        )
    orchestrator = SalesOrchestrator(
        email_generator=generator,
        lead_repo=repo,
        email_client=email_client,
        campaign=campaign,
        sender_name=(sender_name or "").strip() or None,
        sender_position=(sender_position or "").strip() or None,
        sender_company=(sender_company or "").strip() or None,
        sender_contact=(sender_contact or "").strip() or None,
        company_lookup=_get_company_lookup(),
        contact_enricher=_get_contact_enricher(),
        website_summarizer=_get_website_summarizer(),
        html_converter=html_converter,
        guardrail_check=guardrail_check,
    )
    guardrail_message = " ".join(
        filter(None, [campaign.name, campaign.product_description])
    )
    actual_dry = dry_run or not (config.SENDGRID_API_KEY and (sender_email or config.SENDER_EMAIL))
    if actual_dry and not dry_run:
        result = orchestrator.run_step(
            status_to_target="new",
            dry_run=True,
            guardrail_message=guardrail_message or None,
        )
        if result.get("blocked_by_guardrail"):
            return "Blocked by guardrail."
        return (
            f"Generated: {result['generated']}, Sent: 0 (dry run — set "
            "SENDGRID_API_KEY and Sender email to send), Failed: 0."
        )
    result = orchestrator.run_step(
        status_to_target="new",
        dry_run=actual_dry,
        guardrail_message=guardrail_message or None,
    )
    if result.get("blocked_by_guardrail"):
        return "Blocked by guardrail."
    return (
        f"Generated: {result['generated']}, Sent: {result['sent']}, "
        f"Failed: {result['failed']}."
    )


def build_ui() -> gr.Blocks:
    """Build the Gradio Blocks interface."""
    with gr.Blocks(title="AI SDR Outreach") as app:
        gr.Markdown("# AI SDR Outreach")
        gr.Markdown(f"**Config:** {_config_status()}")
        with gr.Accordion("Quick start", open=False):
            gr.Markdown(
                "\n".join(
                    [
                        "**Before you start**",
                        "- Fill sender details, campaign, and leads first.",
                        "- Preview emails before sending or running batch.",
                        "",
                        "**Recommended flow**",
                        "1. Fill sender details in **Sender**.",
                        "2. Create or select a campaign in **Campaign**.",
                        "3. Add leads in **Leads** and select one for preview.",
                        "4. Generate a draft in **Preview & Run**, then edit subject/body.",
                        "5. Send one email or run batch for all **new** leads.",
                        "",
                        "**Common issues**",
                        "- Missing product description blocks generation.",
                        "- Missing lead email blocks sending.",
                        "- If sending is unavailable, use dry run until config is ready.",
                    ]
                )
            )

        with gr.Tabs():
            with gr.Tab("Sender"):
                gr.Markdown(
                    "Set the sender identity used in generated emails. "
                    "At minimum, provide sender email to send messages."
                )
                sender_email = gr.Textbox(
                    label="Sender email",
                    value=config.SENDER_EMAIL or "",
                    placeholder="you@company.com",
                )
                sender_name = gr.Textbox(
                    label="Sender name",
                    value=config.SENDER_NAME or "",
                    placeholder="Your Name",
                )
                sender_position = gr.Textbox(
                    label="Sender position",
                    value=config.SENDER_POSITION or "",
                    placeholder="e.g. Founder",
                )
                sender_company = gr.Textbox(
                    label="Sender company",
                    value=config.SENDER_COMPANY or "",
                    placeholder="Company name",
                )
                sender_contact = gr.Textbox(
                    label="Sender contact",
                    value=config.SENDER_CONTACT or "",
                    placeholder="e.g. email or phone",
                )

            with gr.Tab("Campaign"):
                gr.Markdown(
                    "Use an existing campaign or create a new one. "
                    "Product / offer description is required to generate emails."
                )
                campaign_dropdown = gr.Dropdown(
                    label="Use existing campaign",
                    choices=_campaign_choices(),
                    value="",
                )
                campaign_name = gr.Textbox(
                    label="Campaign name (for new)",
                    placeholder="e.g. Q1 launch",
                )
                product_description = gr.Textbox(
                    label="Product / offer description",
                    lines=4,
                    placeholder="What you're selling or offering.",
                )
                tone_dropdown = gr.Dropdown(
                    label="Tone",
                    choices=_tone_choices(),
                    value="professional",
                )
                campaign_dropdown.change(
                    fn=on_campaign_select,
                    inputs=[campaign_dropdown],
                    outputs=[
                        product_description,
                        tone_dropdown,
                        campaign_name,
                    ],
                )

            with gr.Tab("Leads"):
                gr.Markdown(
                    "Add leads one-by-one or in CSV format (`email,name,company,notes`). "
                    "Select a lead to auto-fill the preview form."
                )
                gr.Markdown("**Lead list** — Title and Industry from cache.")
                lead_status_filter = gr.Dropdown(
                    label="Show leads",
                    choices=[("New", "new"), ("Contacted", "contacted"), ("All", "all")],
                    value="new",
                )
                lead_table = gr.Dataframe(
                    label="Leads",
                    headers=["Email", "Name", "Company", "Title", "Industry", "Status", "LinkedIn"],
                    value=get_lead_list("new"),
                    interactive=False,
                )
                lead_preview_dropdown = gr.Dropdown(
                    label="Select lead for preview",
                    choices=get_lead_choices(),
                    value=None,
                    allow_custom_value=False,
                )
                def _refresh_lead_list_and_dropdown(status_filter: str) -> tuple:
                    return get_lead_list(status_filter), gr.update(choices=get_lead_choices())
                lead_refresh_btn = gr.Button("Refresh")
                lead_refresh_btn.click(
                    fn=_refresh_lead_list_and_dropdown,
                    inputs=[lead_status_filter],
                    outputs=[lead_table, lead_preview_dropdown],
                )
                lead_status_filter.change(
                    fn=_refresh_lead_list_and_dropdown,
                    inputs=[lead_status_filter],
                    outputs=[lead_table, lead_preview_dropdown],
                )
                gr.Markdown(
                    "Select a lead above to fill the form below; then use **Preview & Run** to test."
                )
                gr.Markdown("**Single lead**")
                lead_email = gr.Textbox(label="Email", placeholder="lead@company.com")
                lead_name = gr.Textbox(label="Name", placeholder="Full name")
                lead_company = gr.Textbox(label="Company", placeholder="Company name")
                lead_notes = gr.Textbox(
                    label="Notes (optional)",
                    placeholder="e.g. VP Operations",
                )
                lead_preview_dropdown.change(
                    fn=get_lead_for_preview,
                    inputs=[lead_preview_dropdown],
                    outputs=[lead_email, lead_name, lead_company, lead_notes],
                )
                add_one_btn = gr.Button("Add this lead")
                single_status = gr.Textbox(label="Status", interactive=False)
                add_one_btn.click(
                    fn=lambda e, n, c, o: (add_single_lead(e, n, c, o), gr.update(choices=get_lead_choices())),
                    inputs=[lead_email, lead_name, lead_company, lead_notes],
                    outputs=[single_status, lead_preview_dropdown],
                )
                gr.Markdown("**Bulk (CSV)** — columns: email, name, company, notes")
                csv_input = gr.Textbox(
                    label="Paste CSV",
                    lines=6,
                    placeholder="email,name,company,notes\n...",
                )
                add_bulk_btn = gr.Button("Add leads from CSV")
                bulk_status = gr.Textbox(label="Status", interactive=False)
                add_bulk_btn.click(
                    fn=lambda csv: (add_leads_from_csv(csv), gr.update(choices=get_lead_choices())),
                    inputs=[csv_input],
                    outputs=[bulk_status, lead_preview_dropdown],
                )

            with gr.Tab("Preview & Run"):
                gr.Markdown(
                    "Generate a preview for the selected lead, edit the draft, then send. "
                    "Use Run step to process all **new** leads in batch."
                )
                gr.Markdown(
                    "**Preview** uses the single lead form and current campaign. "
                    "Ensure **Campaign** has a product description and **Leads** has a selected lead (or fill the single-lead form). "
                    "Edit subject/body below, then send if needed."
                )
                preview_btn = gr.Button("Preview email")
                context_used_md = gr.Markdown(label="Context used", value="")
                preview_subject = gr.Textbox(
                    label="Subject",
                    placeholder="Generated subject (editable)",
                    lines=1,
                )
                preview_body = gr.Textbox(
                    label="Body",
                    placeholder="Generated body (editable)",
                    lines=10,
                )
                preview_btn.click(
                    fn=preview_generate,
                    inputs=[
                        sender_name,
                        sender_position,
                        sender_company,
                        sender_contact,
                        product_description,
                        tone_dropdown,
                        lead_email,
                        lead_name,
                        lead_company,
                        campaign_name,
                        lead_notes,
                    ],
                    outputs=[context_used_md, preview_subject, preview_body],
                )
                gr.Markdown("*Lead email (in Leads form) required to send.*")
                send_preview_btn = gr.Button("Send this email")
                send_preview_status = gr.Markdown(label="Send result", value="")
                send_preview_btn.click(
                    fn=send_preview_email,
                    inputs=[
                        lead_email,
                        preview_subject,
                        preview_body,
                        sender_email,
                        campaign_name,
                        product_description,
                        lead_notes,
                    ],
                    outputs=[send_preview_status],
                )
                gr.Markdown("**Run step** — generates (and optionally sends) for all **new** leads.")
                dry_run_cb = gr.Checkbox(
                    label="Dry run (do not send)",
                    value=True,
                )
                run_btn = gr.Button("Run step")
                run_out = gr.Textbox(label="Result", interactive=False, lines=3)
                run_btn.click(
                    fn=run_step,
                    inputs=[
                        sender_email,
                        sender_name,
                        sender_position,
                        sender_company,
                        sender_contact,
                        campaign_dropdown,
                        campaign_name,
                        product_description,
                        tone_dropdown,
                        dry_run_cb,
                    ],
                    outputs=[run_out],
                )

        # Reload campaign list on load so dropdown is fresh
        app.load(
            fn=lambda: gr.update(choices=_campaign_choices()),
            outputs=[campaign_dropdown],
        )

    return app


def main() -> None:
    """Launch the Gradio app."""
    app = build_ui()
    app.launch()


if __name__ == "__main__":
    main()
