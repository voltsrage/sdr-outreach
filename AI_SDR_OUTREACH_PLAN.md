# AI SDR Outreach — Single-Notebook Plan

A single-notebook plan for building a modular, SOLID, commercially viable cold outreach app (named `ai_sdr_outreach.ipynb`) with clear phases, module boundaries, and comment/docstring conventions.

---

## Notebook name and location

- **File:** `2_openai/ai_sdr_outreach.ipynb`
- **Purpose:** One self-contained notebook implementing the full app (no separate `.py` files). Modules are logical sections within the notebook, each with a markdown header and one or more code cells.

---

## High-level architecture

```mermaid
flowchart LR
  subgraph config [Config and env]
    Env[.env / load_dotenv]
  end
  subgraph m1 [Module 1: Email Brain]
    PB[PromptBuilder]
    EG[EmailGenerator]
  end
  subgraph m2 [Module 2: Leads and campaigns]
    Models[Lead, Campaign, SequenceStep]
    Repo[LeadRepository]
  end
  subgraph m3 [Module 3: Email delivery]
    IF[EmailClient protocol]
    SG[SendGridClient]
  end
  subgraph m4 [Module 4: Orchestrator]
    SO[SalesOrchestrator]
  end
  Env --> EG
  Env --> SG
  PB --> EG
  Models --> Repo
  SO --> EG
  SO --> Repo
  SO --> SG
```

---

## Phase 1: Notebook header and plan (markdown)

- First cell: title **"AI SDR Outreach — Modular Cold Email System"** and short description.
- Second cell: **Plan table** — columns Phase, Module, Purpose; rows for each of the five phases below.
- Optional third cell: **SOLID mapping** — one bullet per letter (S/O/L/I/D) and how this notebook respects it (e.g. "EmailClient protocol = Open/Closed").

No code; sets expectations and makes the notebook resume-friendly.

---

## Phase 2: Imports and config

- **Single code cell.**
- Imports: `os`, `dataclasses`, `typing` (e.g. `Protocol`, `Optional`, `List`), `dotenv`, `openai`, `sendgrid` + helpers. Use same stack as `2_lab2.ipynb` where relevant (e.g. `load_dotenv(override=True)`).
- Config: read from env (e.g. `OPENAI_API_KEY`, `SENDGRID_API_KEY`, optional `SENDER_EMAIL`, `DEFAULT_RECIPIENT`). No hardcoded secrets.
- **Comments:** One line above the config block explaining that all config comes from env for security and flexibility.

---

## Phase 3: Module 1 — Email Brain

**Responsibility:** Generate cold email subject and body from lead + campaign context. Single place for LLM usage.

- **PromptBuilder (class or functions):**
  - Inputs: lead name, company name, product description, optional tone (e.g. `"professional"` | `"witty"` | `"concise"`).
  - Output: string prompt for the model.
  - **Comment:** Explain that this isolates prompt construction so changes to wording or structure stay in one place (Single Responsibility).

- **EmailGenerator:**
  - Uses OpenAI client (or compatible) to call the model; uses PromptBuilder to build the prompt.
  - Returns a simple dataclass or dict: `subject: str`, `body: str` (plain text).
  - **Comment:** Explain that this is the only component that talks to the LLM for email generation, making it easy to swap model or add retries later.

- **Docstrings:** One-line docstring per function/class describing purpose and main args/return. No need for full reST; keep simple.

---

## Phase 4: Module 2 — Leads and campaigns

**Responsibility:** Represent leads, campaigns, and sequence steps; provide a repository abstraction so storage can be swapped (in-memory now, SQLite later if desired).

- **Data models (dataclasses):**
  - `Lead`: id, email, name, company, status (e.g. `new` | `contacted` | `replied` | `unsubscribed`), optional notes.
  - `Campaign`: id, name, product_description, default_tone.
  - `SequenceStep`: campaign_id, step_index, delay_days, optional prompt_override (e.g. "follow-up" vs "initial").
  - **Comment:** Explain that these are plain data containers; behavior lives in the repository (separation of data and access logic).

- **LeadRepository (class):**
  - In-memory store (e.g. `dict` or `list`) for leads and optionally campaigns.
  - Methods: `add_lead`, `get_leads_by_status`, `get_lead`, `update_lead_status`, and optionally `add_campaign`, `get_campaign`.
  - **Comment:** Explain that callers depend on this interface only; implementation can be replaced with SQLite or API later (Dependency Inversion / Open-Closed).

- **Docstrings:** One line per method: what it does and main parameters.

---

## Phase 5: Module 3 — Email delivery

**Responsibility:** Send emails via a provider. Abstract interface so SendGrid can be replaced without changing the orchestrator.

- **EmailClient protocol (typing.Protocol):**
  - Method: `send(to: str, subject: str, body: str, html_body: Optional[str] = None) -> bool` (or returns a result object with success/error).
  - **Comment:** Explain that the orchestrator depends on this protocol, not on SendGrid (Liskov: any implementation can be substituted).

- **SendGridEmailClient (class):**
  - Implements the protocol; uses `sendgrid` and env for API key and sender.
  - Wraps SendGrid API in try/except; returns success/failure, does not raise to caller (or document clearly if it does).
  - **Comment:** Explain that this is the only place that knows about SendGrid; adding Resend etc. would mean a new class implementing the same protocol.

- **Docstrings:** One line for the protocol and for `send`; one line for the class and for its `send` implementation.

---

## Phase 6: Module 4 — Orchestrator

**Responsibility:** Compose Email Brain, LeadRepository, and EmailClient to run one "step" of outreach: get leads to contact, generate email, send, update status.

- **SalesOrchestrator (class):**
  - Constructor takes: `email_generator` (EmailGenerator), `lead_repo` (LeadRepository), `email_client` (EmailClient), and optionally `campaign` or campaign_id.
  - Method: `run_step(step_index: int = 0)` or `run_initial_step()`:
    - Get leads in status `new` (or appropriate for step).
    - For each lead: call EmailGenerator with lead + campaign context → call EmailClient.send → update lead status to `contacted`.
  - **Comments:** (1) Constructor receives dependencies so they can be mocked in tests or swapped (Dependency Injection). (2) `run_step` describes the flow in 2–3 lines above the method.

- **Docstrings:** One line for the class and for `run_step`.

---

## Phase 7: Persistence and demo run

**Responsibility:** Wire real implementations, load config, and run one end-to-end demo.

- **Config validation (optional):** One small function or block that checks required env vars are set and prints a clear message if not (e.g. "Set OPENAI_API_KEY and SENDGRID_API_KEY in .env").
- **Composition root (single cell):**
  - Build: PromptBuilder, EmailGenerator, LeadRepository (with one sample campaign and 1–2 sample leads), SendGridEmailClient, SalesOrchestrator.
  - Pass dependencies into SalesOrchestrator.
  - **Comment:** "Composition root: wire concrete implementations here; orchestrator stays unaware of SendGrid or storage details."
- **Demo run (one cell):**
  - Call `orchestrator.run_step(0)` (or equivalent).
  - Print a short summary: e.g. "Sent N emails; leads updated."
  - Optional: if SendGrid is not configured, print "Skipping send; set SENDGRID_API_KEY to send real emails" and only run generation + status updates (dry run).
- **Comment:** Explain that this cell is the only place that instantiates concrete classes; the rest of the notebook is modular and testable.

---

## SOLID and scalability summary

SOLID here means: **S**ingle Responsibility, **O**pen-Closed, **L**iskov Substitution, **I**nterface Segregation, **D**ependency Inversion.

| Principle | How the notebook respects it |
|-----------|------------------------------|
| **S**ingle responsibility | PromptBuilder only builds prompts; EmailGenerator only calls LLM; EmailClient only sends; Orchestrator only coordinates. |
| **O**pen/closed | New email providers = new class implementing EmailClient. New storage = new repository implementation. |
| **L**iskov | All EmailClient implementations are interchangeable for the orchestrator. |
| **I**nterface segregation | Small interfaces: EmailClient has one method; repository has a few focused methods. |
| **D**ependency injection | Orchestrator receives generator, repo, and client; no global clients or repos. |

**Scalability:** Logic is in small functions/classes with clear boundaries; adding SQLite, more sequence steps, or a second email style is a local change (new repo implementation, new step in orchestrator, or new tone in PromptBuilder).

---

## Comment and docstring convention

- **Module/section:** One markdown cell per module with title (e.g. "## Module 1: Email Brain") and 1–2 sentences on the module's role.
- **Classes:** One-line docstring: "Purpose of this class."
- **Functions/methods:** One-line docstring: "What it does; main args/return in one line if helpful."
- **Non-obvious blocks:** Single-line comment above the block (e.g. "Composition root: wire implementations here").
- No need for lengthy reST or type info in docstrings if type hints are already on the signatures.

---

## Deliverable

- One notebook file: **`2_openai/ai_sdr_outreach.ipynb`**.
- Order of cells: Plan (markdown) → Imports/Config (code) → Module 1 (markdown + code) → Module 2 (markdown + code) → Module 3 (markdown + code) → Module 4 (markdown + code) → Persistence & Demo (markdown + code).
- All logic in code cells; no separate `.py` files. Dependencies aligned with the existing lab (e.g. `openai`, `sendgrid`, `python-dotenv`).
