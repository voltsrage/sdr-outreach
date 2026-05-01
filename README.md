---
title: sdr_outreach
app_file: sdr_gradio_app.py
sdk: gradio
sdk_version: 5.49.1

---

# AI SDR Outreach

An AI-powered cold email generation and delivery system for sales development. Generate personalized, tone-controlled cold emails at scale using OpenAI, optionally enrich leads with company and contact data via Apollo, and send through SendGrid — all from a Gradio web UI.

## Features

- **AI Email Generation** — GPT-4o-mini generates personalized subject lines and bodies with configurable tones: Professional, Concise, Formal, Friendly, Consultative, Direct, Witty
- **Lead & Campaign Management** — Track leads (email, name, company, notes) with statuses (`new`, `contacted`, `replied`, `unsubscribed`) and reusable campaigns
- **Lead Enrichment** (optional) — Apollo integration for company industry/size/news and contact title/LinkedIn; results cached in SQLite
- **Website Summarization** (optional) — Fetches and summarizes company websites via OpenAI for richer email context
- **Email Delivery** — SendGrid integration with optional auto-conversion to HTML; dry-run mode when unconfigured
- **Guardrails** — Optional name-check to detect personally-targeted instruction injection in campaign/notes fields
- **Web UI** — Five-tab Gradio interface: Sender, Campaign, Leads, Preview & Run

## Quickstart

```bash
pip install -r requirements.txt
cp .env_example .env
# Edit .env with your API keys
python sdr_gradio_app.py
```

Opens at `http://127.0.0.1:7860`.

## Configuration

Create a `.env` file in the project root. Only `OPENAI_API_KEY` is required to generate emails; the rest unlock sending and enrichment features.

| Variable | Required | Description |
|---|---|---|
| `OPENAI_API_KEY` | Yes | Email generation, HTML conversion, guardrails, website summarization |
| `SENDGRID_API_KEY` | No | Sending emails (dry-run if omitted) |
| `SENDER_EMAIL` | No | From address for sent emails |
| `SENDER_NAME` | No | Pre-fill sender tab |
| `SENDER_POSITION` | No | Pre-fill sender tab |
| `SENDER_COMPANY` | No | Pre-fill sender tab |
| `SENDER_CONTACT` | No | Pre-fill sender tab |
| `COMPANY_LOOKUP_API_KEY` | No | Apollo company lookup key |
| `COMPANY_LOOKUP_PROVIDER` | No | Lookup provider (default: `apollo`) |
| `ENRICHMENT_API_KEY` | No | Apollo contact enrichment key |
| `ENRICHMENT_PROVIDER` | No | Enrichment provider (default: `apollo`) |
| `WEBSITE_SUMMARY_ENABLED` | No | Set to `1` to enable website summarization |
| `ENRICHMENT_CACHE_TTL_DAYS` | No | Cache expiry in days (omit for no expiry) |
| `OUTREACH_DB_PATH` | No | SQLite DB path (default: `outreach.db`) |
| `SEND_HTML_EMAILS` | No | Convert body to HTML (default: `true`) |
| `GUARDRAIL_NAME_CHECK_ENABLED` | No | Set to `1` to enable name injection guardrail |

## Architecture

```
Gradio UI (Sender / Campaign / Leads / Preview & Run)
        │
        ├── Config (.env)
        ├── Repository (SQLite) — leads, campaigns, activities
        ├── Email Brain — PromptBuilder + EmailGenerator (OpenAI)
        ├── Enrichment Pipeline
        │     ├── CompanyLookup (Apollo / NoOp)
        │     ├── ContactEnricher (Apollo / NoOp)
        │     └── WebsiteSummarizer (LLM / NoOp)  — all SQLite-cached
        ├── Guardrails (name check via OpenAI structured output)
        ├── Orchestrator (batch runner — coordinates all above)
        └── EmailClient (SendGrid)
```

**Single send flow:** select lead → enrich (cached) → build prompt → generate via OpenAI → preview/edit → send via SendGrid → update lead status + log activity

**Batch flow:** get all `new` leads → repeat single send flow for each → return summary

## Project Structure

```
sdr_outreach/
├── sdr_gradio_app.py        # Gradio UI entry point
├── requirements.txt
├── .env_example
└── sdr_outreach/            # Python package
    ├── config.py            # Env loading
    ├── models.py            # Lead, Campaign, GeneratedEmail, Touchpoint
    ├── repository.py        # LeadRepository protocol + SQLite impl
    ├── email_brain.py       # PromptBuilder, EmailGenerator, TONES
    ├── delivery.py          # EmailClient protocol + SendGrid impl
    ├── company_lookup.py    # CompanyLookup protocol + Apollo impl
    ├── contact_enricher.py  # ContactEnricher protocol + Apollo impl
    ├── website_summarizer.py
    ├── enrichment_cache.py  # SQLite caching layer
    ├── orchestrator.py      # SalesOrchestrator (batch runner)
    ├── guardrails.py        # check_personal_name_in_message()
    └── html_email.py        # text_to_html_body()
```

## Extending

The codebase uses protocols (interfaces) for all external integrations, making it straightforward to swap providers:

- **New email provider** — implement the `EmailClient` protocol in `delivery.py`
- **New enrichment source** — implement `CompanyLookup` or `ContactEnricher` protocols
- **New storage backend** — implement `LeadRepository` in `repository.py`
- **New email tone** — add to `TONES` and `TONE_DESCRIPTIONS` in `email_brain.py`

## Tech Stack

- [OpenAI](https://platform.openai.com/) — email generation, HTML conversion, guardrails
- [Gradio](https://www.gradio.app/) — web UI
- [SendGrid](https://sendgrid.com/) — email delivery
- [Apollo](https://www.apollo.io/) — lead enrichment
- SQLite — persistence and enrichment cache
- [Pydantic](https://docs.pydantic.dev/) — structured output schemas
