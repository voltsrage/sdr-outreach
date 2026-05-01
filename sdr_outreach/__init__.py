"""SDR Outreach: cold email generation, leads, campaigns, and delivery."""

from sdr_outreach.company_lookup import (
    ApolloCompanyLookup,
    CompanyLookup,
    NoOpCompanyLookup,
    domain_for_lead,
)
from sdr_outreach.config import check_config
from sdr_outreach.contact_enricher import (
    ApolloContactEnricher,
    ContactEnricher,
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
from sdr_outreach.delivery import EmailClient, SendGridEmailClient
from sdr_outreach.email_brain import (
    TONE_DESCRIPTIONS,
    TONES,
    EmailGenerator,
    PromptBuilder,
    build_context_snippet,
)
from sdr_outreach.models import (
    Campaign,
    GeneratedEmail,
    Lead,
    SequenceStep,
    Touchpoint,
)
from sdr_outreach.orchestrator import SalesOrchestrator
from sdr_outreach.repository import (
    InMemoryLeadRepository,
    LeadRepository,
    SQLiteLeadRepository,
)
from sdr_outreach.website_summarizer import (
    LLMWebsiteSummarizer,
    NoOpWebsiteSummarizer,
    WebsiteSummarizer,
    url_for_lead,
)

__all__ = [
    "ApolloCompanyLookup",
    "ApolloContactEnricher",
    "CachedCompanyLookup",
    "CachedContactEnricher",
    "CachedWebsiteSummarizer",
    "Campaign",
    "CompanyLookupCache",
    "ContactEnrichmentCache",
    "CompanyLookup",
    "ContactEnricher",
    "EmailClient",
    "EmailGenerator",
    "GeneratedEmail",
    "InMemoryLeadRepository",
    "Lead",
    "LeadRepository",
    "LLMWebsiteSummarizer",
    "NoOpCompanyLookup",
    "NoOpContactEnricher",
    "NoOpWebsiteSummarizer",
    "PromptBuilder",
    "SalesOrchestrator",
    "SendGridEmailClient",
    "SequenceStep",
    "Touchpoint",
    "SQLiteLeadRepository",
    "TONE_DESCRIPTIONS",
    "TONES",
    "WebsiteSummaryCache",
    "WebsiteSummarizer",
    "check_config",
    "domain_for_lead",
    "url_for_lead",
    "build_context_snippet",
]
