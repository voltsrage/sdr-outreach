# AI SDR Outreach — Gradio App

Web UI for AI-powered sales development outreach: manage sender/campaign/leads, generate personalized emails with OpenAI, optionally enrich with Apollo and website summaries, and send via SendGrid.

## Quick start

From the `2_openai` directory:

```bash
python sdr_gradio_app.py
```

From the repo root:

```bash
python 2_openai/sdr_gradio_app.py
```

The app loads configuration from a `.env` file (in the current working directory or project root). Open the URL Gradio prints (e.g. `http://127.0.0.1:7860`) in your browser.

## Requirements

- Python 3.x
- Dependencies: `gradio`, `openai`, `python-dotenv`, and the `sdr_outreach` package (same folder). Optional: `pandas` for a nicer leads table.
- For sending email: SendGrid API key and sender address in `.env`.
- For generation: `OPENAI_API_KEY` in `.env`.

## UI overview

| Tab | Purpose |
|-----|--------|
| **Sender** | Sender email, name, position, company, contact. Values can be pre-filled from `.env`. |
| **Campaign** | Pick an existing campaign or create one: name, product/offer description, tone (Professional, Concise, Formal, etc.). |
| **Leads** | View leads (new / contacted / all) with Title, Industry, LinkedIn from caches. Add a single lead or bulk-import via CSV (`email,name,company,notes`). Select a lead to fill the form used for **Preview & Run**. |
| **Preview & Run** | Generate a preview email for the current lead and campaign (with optional company/contact/website context). Edit subject/body, then send. **Run step** generates (and optionally sends) for all **new** leads in one go. |

## Configuration (`.env`)

Config is read from environment variables (e.g. via `.env` in the project root or `2_openai`).

### Required for email generation

- `OPENAI_API_KEY` — used for email generation (and optional HTML conversion / guardrails).

### Required for sending email

- `SENDGRID_API_KEY` — SendGrid API key.
- `SENDER_EMAIL` — From address for sent emails.

### Sender (optional; can also set in UI)

- `SENDER_NAME`, `SENDER_POSITION`, `SENDER_COMPANY`, `SENDER_CONTACT` — Pre-fill the Sender tab.

### Optional enrichment

- `COMPANY_LOOKUP_API_KEY`, `COMPANY_LOOKUP_PROVIDER=apollo` — Company lookup (industry, size, etc.); cached in SQLite.
- `ENRICHMENT_API_KEY`, `ENRICHMENT_PROVIDER=apollo` — Contact enrichment (title, LinkedIn); cached in SQLite.
- `WEBSITE_SUMMARY_ENABLED=1` — Summarize company website for context (uses OpenAI); cached in SQLite.
- `ENRICHMENT_CACHE_TTL_DAYS` — Optional cache TTL in days; omit for no expiry.

### Behavior

- `OUTREACH_DB_PATH` — SQLite DB for leads, campaigns, and caches (default: `outreach.db` in current directory).
- `SEND_HTML_EMAILS` — Set to `false` to send plain text only; default is HTML (body converted via LLM).
- `GUARDRAIL_NAME_CHECK_ENABLED=1` — Block preview/send/run if campaign or notes contain a personal name in instructions.

## Data

- **Leads**: Stored in the SQLite DB; status can be **new** or **contacted**. Run step targets **new** leads only.
- **Campaigns**: Stored in the same DB; select one to reuse product description and tone.
- **Caches**: Company lookup, contact enrichment, and website summaries are cached in the same DB to avoid repeated API calls.

## Flow

1. Set **Sender** and **Campaign** (product description + tone).
2. Add **Leads** (single form or CSV: `email,name,company,notes`).
3. In **Preview & Run**, pick a lead (or rely on the single-lead form), click **Preview email**, then edit and **Send this email** if desired.
4. Use **Run step** to generate (and optionally send) to all **new** leads; uncheck **Dry run** only when SendGrid and sender are configured.

Without `SENDGRID_API_KEY` and `SENDER_EMAIL`, the app runs in dry-run mode (generation only, no sends).
