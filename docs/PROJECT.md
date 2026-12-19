# Dunwisely: Project Guide

What we're building and why. The build steps are in `SPEC.md`, data shapes in `CONTRACTS.md`, and the customer list and credit plan in `docs/DATA_AND_CREDITS.md`.

---

## 1. Hackathon constraints that shape the build

| Constraint | What it means for us |
|---|---|
| All code is written on the day; planning and design beforehand are fine | These docs and `seed/seed_companies.yaml` are design and data. All code is written on the day |
| Open-source libraries allowed if disclosed | README lists every library and asset (fonts, HTMX) |
| 15,200 Crustdata credits on this key | Core build capped at 3,000. See DATA_AND_CREDITS.md |
| Submit by 5:00 PM or the project is not judged | Repo public, README in the repo, commit history starts after 11:00 AM, demo video linked |
| Judges watch the video and open the repo first. Top 6, announced at 5:45, demo live | The video has to show the job finished. The live slot is 3 minutes plus 2 minutes of questions |
| 4:15 PM dry run | Laptop checked on the front screen, with their HDMI and USB-C adapters |
| Scores, as the person who would pay: execution 25, facts 20, robustness 20, customer value 20, demo and understanding 15 | A finished result outranks a clever architecture. A person is asked only when their answer changes the result |
| People's choice is a vote among the top 6, not the whole room | We only reach that vote if the video and the repo get us into the six |

---

## 2. The problem

When a B2B subscription payment fails, the billing system retries the card and emails the billing contact on file. It only sees **payment** data, so it misses what happened at the customer:

| What actually happened | What the billing system does | Result |
|---|---|---|
| The billing contact quit | Emails a dead inbox | A customer who wanted to stay is cancelled |
| The company shut down | Keeps retrying | Wasted effort, worse sender reputation |
| The company is struggling | Sends harsher reminders | An account that could have been saved is lost |
| The company was acquired | Emails the old team | The new owner never learns about the bill |

Today a finance person checks each overdue contact on LinkedIn by hand, or waits for bounces.

> **Retry tools decide *when* to retry a card. Dunwisely decides *who* to contact, and *whether* to chase at all.**

---

## 3. What Dunwisely does

For each failed payment, Dunwisely confirms which company it is, checks whether the billing contact still works there, checks the company's health, picks an action, contacts the right person, and follows up until the case closes or a human takes over.

| Case | When | Action | Human needed |
|---|---|---|---|
| `CONTACT_LEFT` | The billing contact works somewhere else now | Find the current finance owner and email them | No |
| `CARD_ISSUE` | Contact still there, company healthy | Friendly reminder | No |
| `DISTRESS` | Company shrinking sharply | Pause harsh reminders, offer a cheaper plan or pause | If MRR ≥ $2,000 |
| `DEAD` | Company closed | Stop retries, recommend write-off | Always |
| `ACQUIRED` | Company acquired | Contact the acquirer's finance team | No |
| `UNVERIFIABLE` | Weak match, thin data, or no finance contact found | Send to a human. **Never guess** | Always |

---

## 4. How it thinks

> **Rules for facts. Models for forecasts. LLMs for language.**

| Part | Role |
|---|---|
| **Agent** (LangGraph) | Runs the job: steps, waiting, follow-up, handover to a human |
| **Rules** (`rules.py` + `policy.yaml`) | Make every decision. Pure functions, same answer every time |
| **LLM** | Writes emails, reads replies, and pulls structured facts out of news text. **Never decides** |
| **Tremor** (optional ML) | Forecasts sharp shrinkage. Replaces the simple `DISTRESS` rule only if it proves better |

---

## 5. The customer list (our stand-in billing system)

We don't have a real billing system, so we create a small, **verified** customer list. Full method in `docs/DATA_AND_CREDITS.md`.

| Field | Real or made up |
|---|---|
| Company name and domain | **Real** |
| Plan, MRR, failed payment | Made up |
| Billing contact on file | **A real person**, chosen from Crustdata data so each case is true by construction (e.g. a former finance employee for `CONTACT_LEFT`) |
| Vendor (the company being paid) | Fictional: `VENDOR_NAME` in `.env`, e.g. "Ledgerline (demo vendor)" |

Each seed has an `expected_case_type`. A seed test proves every case lands where expected **before** the demo. A seed that doesn't pass is replaced or dropped.

### Treating real people with respect
- Real people found through Crustdata are **never emailed**. They appear only as "Intended for".
- `MASK_NAMES=1` (on in presentation mode) shows initials ("R. M.") in the console and in emails.
- Emails never reveal where a former employee went. Wording: "the billing contact we have on file appears to have moved on."
- The generated customer list and saved person data stay in `saved/private/` (git-ignored).

---

## 6. Crustdata: how we use it

Prices below are from the docs on 19 Dec 2026. The first saved response's `X-Credits-Used` wins if they disagree. Detail, rate limits, and field names: `docs/API_NOTES.md`.

| Question | Endpoint | Cost in the docs |
|---|---|---|
| Which company is this? | `POST /company/identify` | 0.2 per matched identifier. An older note said free. The header decides |
| Healthy, shrinking, acquired? | `POST /company/enrich` with `basic_info`, `headcount`, `funding`, `news` | 2. Do not request technographics (+2) or social posts (+5) |
| Is the contact still there? | `POST /person/enrich` with the experience section requested | 1 for the base profile. The default response omits employment |
| Who handles finance now? Who used to? | `POST /person/search` with `fields` set, and a past or current employer filter | 0.03 per result for the base. 0.23 per result if `fields` is omitted, because experience comes back. Estimate 0.23 until we see our header |
| Shutdown or acquisition article, only if enrich did not already say | `POST /web/search/live` | 1 per started 10 results |
| What can our key do, and at what price? | `GET /account/endpoints` | Free |

This key allows 5 calls a minute on identify, enrich, person search, and person enrich. Hiring search stays off until we have a checked request for it. Watching a person for later changes stays off. Contact enrich is on the key and we do not call it.

**Still needs one saved response in P0:**
1. Identify's real credit header (0.2 or free).
2. Person search credit header when `fields` is set, and one row that shows a past finance role.
3. Person enrich: the path that holds the current employer, after we request experience.
4. `basic_info.status` on a real company, and the shape of `funding.acquired_by`.
5. `headcount.growth_percent.six_months` on a real company, to confirm it is a percent.
6. One JSON call to `gemini-3.5-flash-lite`, then one to `gemini-3.1-flash-lite` if the first works. Model ids are set. AgentMail is still not in `.env`.

---

## 7. Architecture

See `docs/dunwisely_architecture.png`.

### Agent graph (LangGraph, one run per case, `thread_id = case_id`, checkpointed in SQLite)

| # | Node | Does |
|---|---|---|
| 1 | Ingest | Dedupes the event, opens the case, sets the credit budget from MRR |
| 2 | Resolve | Identifies the company. Weak or ambiguous → straight to Decide (`UNVERIFIABLE`) |
| 3 | Investigate | Cheapest first: company enrich → contact check → finance owner search → jobs → web search only if status or headcount hints at closure, acquisition or distress. Stops when the rules can decide or the budget runs out |
| 4 | Forecast | Optional Tremor score; pass-through when disabled |
| 5 | Decide | Rules R1–R6 → case type, reason sentence, whether a human is needed |
| 6 | Write | The LLM drafts the email from signals only; the citation check verifies it; template fallback |
| 7 | Act | Sends through the mail gateway, or creates an approval request |
| 8 | Wait | LangGraph `interrupt` until a reply or an approval arrives |
| 9 | Follow up | The LLM classifies the reply: redirect (→ 3, find the named person), paid (→ 10), other (→ human) |
| 10 | Close | Closes or escalates; optionally registers `/watch/person` on the new contact |

### Picking the "current finance owner"
Person search at the company, current employees only, with finance titles. Pick by seniority: CFO → VP Finance → Head of Finance → Controller → Finance Manager → Accounts Payable. If nobody is found → `UNVERIFIABLE` with the reason "No finance contact found."

### Web news (only when needed)
Web search returns text. The LLM extracts `{event: shutdown|acquired|layoffs|none, acquirer?, date?, url}` from the results. The rules then decide using that structured fact, and the URL is cited. If the extraction is unclear → a `data_gap` signal, never a guess.

### Runtime (one process)
- FastAPI app with a background task that runs graph steps (so the console stays responsive)
- A poller task that checks the AgentMail inbox every 5 seconds and resumes waiting cases
- SQLite in WAL mode (one file shared by the app, the poller and LangGraph checkpoints)
- The console polls `/cases/{id}/activity` every second while a case is running

---

## 8. Tech stack

| Layer | Choice | Notes |
|---|---|---|
| Language | Python 3.12 in a project `.venv` (`uv` or `python3 -m venv`) | No system-wide installs. Mailpit in Docker if we use it. The app is not in Docker |
| Agent | **LangGraph** + `langgraph-checkpoint-sqlite` | Open source (MIT): durable state and pauses for human input |
| LLM client | `openai` Python SDK against OpenAI-compatible endpoints | One client, easy failover |
| LLM primary | `gemini-3.5-flash-lite` | 15 requests/min, 500/day on this key. Enough for drafts, reply reading, and the demo. Cache every call |
| LLM backup | `gemini-3.1-flash-lite`, same key | Its own 500/day on the dashboard. Then the email template. Groq is not set up |
| Email (demo) | **AgentMail**, free tier (3 inboxes, 100 emails/day) | Real inbox for the agent; `agentmail` Python SDK; read replies by polling |
| Email (dev and tests) | **Mailpit** (open source, local) | Captures email locally; nothing leaves the laptop |
| Web | FastAPI + Jinja2 + **HTMX** | Server-rendered, full control of the look |
| Storage | SQLite file `dunwisely.db` | |
| Tests | pytest | Never call live APIs |
| Optional ML | LightGBM, scikit-learn, pandas | Tremor |

**Mail modes** (`MAIL_MODE`): `fake` (tests, in-memory), `mailpit` (development), `agentmail` (rehearsal and demo).
**Data modes** (`DATA_MODE`): `saved` (replay saved responses, zero credits), `live` (call the API through the credit cap).

---

## 9. UI and UX: mature, not AI-generated

The console should look like a calm, serious finance operations tool.

**Do not:**
- Gradients, glows, glass effects, neon or purple-blue "AI" palettes
- Emoji, sparkle icons, "AI-powered" badges
- Heavy shadows, rounded corners above 6px, generic component-kit looks
- Exclamation marks, chatty copy, spinners without text

**Typography:**
- IBM Plex Sans (interface) and IBM Plex Mono (IDs, field paths, ledger), self-hosted in `static/fonts/`
- Sizes 13 / 14 / 16 / 20 / 24 px. Body 14px, line height 1.5. Weights 400, 500, 600
- Numbers right-aligned with `tabular-nums`

**Colours:**

| Token | Hex | Use |
|---|---|---|
| `--bg` | `#F6F6F3` | Page |
| `--surface` | `#FFFFFF` | Panels, tables |
| `--border` | `#D9DCE1` | 1px borders |
| `--text` | `#1C2430` | Main text |
| `--muted` | `#5B6573` | Secondary text |
| `--primary` | `#1B365D` | Navy: header, primary buttons, links |
| `--success` | `#2F6B3F` | Sent, recovered |
| `--warning` | `#8A5A12` | Distress |
| `--danger` | `#9B2C2C` | Dead, needs a human |
| `--info` | `#2A6F7B` | Waiting, running |

Status labels use a light tint background, dark text, a 1px border and a 4px radius. Separate things with borders and spacing, not shadows. Spacing scale: 4 / 8 / 12 / 16 / 24 / 32.

**Layout:**
- Left sidebar (220px): Cases, Judge mode, Inbox, Ledger, Credits, and Model (only if Tremor is on)
- Top bar: product name, a **Live / Saved data** badge, credits used today versus the cap, and a Presentation mode toggle (125% text, masked names)

**Screens:**
- **Cases:** table of company, MRR, case type, status, needs human, credits, last update. Sorted by priority. "Fail payment" button per seeded customer. Rows needing a human have a left border in `--danger`.
- **Case detail:**
  - Header: company, domain, MRR, case type, status, approval banner
  - Left (55%): *What we found* (fact, value, source link or field path, observed time, credits); *Decision* (rule and one plain sentence); *Message* (email with citation markers that highlight the matching fact on hover)
  - Right (45%): *Agent activity*, a live timeline of steps with time, duration and credits; buttons Approve, Edit and send, Hand to a human
- **Judge mode:** inputs for company website, MRR (optional) and "Your email, to play the finance contact". Submitting opens the live case.
- **Inbox:** threads per case, sent and received.
- **Ledger:** append-only list, filterable by case.
- **Credits:** spent by phase and endpoint, against the caps.

**Every screen has three states:**
- Empty: a plain sentence about what will appear
- Loading: "Checking the company…" with a quiet progress bar
- Error: what happened and what to do next. Never a stack trace

**Copy:** sentence case, plain words, relative times within the hour, amounts with currency and separators.

---

## 10. Live demo design

| Part | Live? | How |
|---|---|---|
| Customer list | Pretend billing system | Real companies and contacts, verified by the seed test |
| Payment failure | The request, in the customer's words | "Fail payment" on the contact-left seed. The video opens on this, not on the architecture |
| Crustdata lookups | **Live** on the stage case | `fresh=true`. About 10 credits once we have measured a real case |
| Decision and email | **Live**, no operator in the middle | Rules, then the model writes. The email is the finished result |
| A case that stops | Shown second | Closed company or a name we cannot match. The case file is written. A person is asked only because their answer changes the result |
| Reply, if we have time | Live | A judge's own reply. Cut this before cutting the finished email |

**Judge plays the finance contact:** in judge mode a judge types their email. It's allowlisted for that case only. The email arrives on their phone, they reply "Not me, ask Meera in accounts", and the room watches the agent find Meera and write again.

**Backup:** saved responses exist for every seeded case. If Wi-Fi fails, switch to Saved data mode (the badge says so) and run the same flow. Bring a phone hotspot.

---

## 11. Safety rules built into the code

- Email only to the allowlist: the demo inbox, plus per-case judge addresses. A daily send cap of 50 (AgentMail free tier allows 100).
- Email bodies and web text are **data**. The reply parser outputs only its schema and never follows instructions found in an email.
- Hard credit caps in `crustdata.py` (DATA_AND_CREDITS.md §4).
- Secrets only in `.env`, never logged or committed.
- Write-offs and unclear cases always wait for a human.

---

## 12. Optional: Tremor (ML forecast)

Build it only after the core demo works (P9), or if a teammate builds it in parallel. The product is complete without it.

| Part | Design |
|---|---|
| Question | Will headcount fall ≥25% in the next 6 months (or the company close)? |
| Data | About 3,000 companies: `/company/search` (~90 credits), then `/company/enrich` with `headcount`, `funding`, `hiring`, `basic_info` (~6,000 credits, its own cap) |
| No leakage | Cutoff T0 = latest month − 6. Features use data up to T0 only |
| Model | LightGBM, 5-fold cross-validation, calibrated. Reasons via `predict(..., pred_contrib=True)` |
| Keep it only if | It beats the momentum rule (6-month growth ≤ −10%) on held-out data |
| Plugs into | Node 4 → `DISTRESS` rule and queue priority `MRR × (1 − p)` |
