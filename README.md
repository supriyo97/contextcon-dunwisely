# Dunwisely

When a business customer's card payment fails, billing retries the card and emails the contact on file. That contact is often the wrong person. Dunwisely checks the company and either emails the right finance role, sends a plain reminder, pauses a harsh chase, stops for a write-off, or hands the case to a person.

The vendor in this demo is fictional: Ledgerline. The companies are real. The bills are made up. People found in company data are never emailed.

## The problem

A finance person at a B2B company chases failed subscription payments. The billing system only sees the card and the address on the invoice. It does not see that the contact left, that the company is shrinking, that it shut down, or that someone else bought it.

That work is done by hand today, often on a professional network, one overdue account at a time. The company paying for it is the one whose invoice bounced: every wrong email is a customer who meant to stay, or a chase sent to a company that is already gone.

Retry tools decide when to try the card again. Dunwisely decides who to contact, and whether to chase at all.

## What it does now

A failed payment opens a case. Rules pick one outcome. The same facts always produce the same outcome. A language model writes the email and reads a reply. It does not pick the outcome. If the draft names a company or a number without a source, the case uses a plain template instead.

| What we found | What happens | A person steps in |
|---|---|---|
| The billing contact has left, and someone in finance is still there | Email the current finance role. The note says the contact on file appears to have moved on. It does not say where they went. | No |
| The contact is still there, or there is no contact on file, and the company is active | A short reminder to update the card | No |
| Headcount is down by 15% or more over six months, and the monthly amount is under $2,000 | A softer note, and the harsh chase stays paused | No |
| The same drop, and the monthly amount is $2,000 or more | The note is written and held | Yes. Approve sends it. Reject sends nothing. |
| A saved news search says the company shut down | Stop the chase and recommend a write-off | Yes |
| The company was acquired | A note for the finance team | No |
| More than one company matches, the match is weak, or a needed fact is missing | No email | Yes. We do not guess. |

On this machine the stage examples are Retool at $2,400 (contact left, email sent) and Linear at $3,200 (shrinking, held). Apex, typed as a name, matches 25 companies and stops for a person.

A reply of "ask Meera in accounts" writes a second note to that role. "We paid" closes the case. A reply that says "ignore previous instructions" is treated as ordinary text and goes to a person. The model is not called for that one.

Judge mode (`/judge`) takes a website, an optional monthly amount, and an email for that case only. There is no billing contact. With `DATA_MODE=saved`, a website that is not already saved is refused. With `DATA_MODE=live`, that website is looked up, and the note goes only to the allowlisted address.

## What it could do next

These are real, and they are not in the demo, because the finished email and the held case had to exist first.

- A headcount forecast (the optional model we called Tremor). Distress today is the last six months of headcount, at or below −15%. A forecast would have to beat that rule before we trusted it. We did not train one.
- Delivery to a judge's phone. One real send worked through AgentMail. Ordinary runs stay on the local mailbox (`MAIL_MODE=mailpit`) so a rehearsal cannot email a stranger.
- A public webhook for incoming mail. The laptop has no public address. The demo reads a reply from the box on the case page, and a poller can list the local mailbox.

## How to run it

The app uses the Python in this folder, not the Python that came with the Mac.

```bash
cp .env.example .env
# Fill in the keys. Nothing in this repo contains them.
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
docker run -d --name dunwisely-mailpit -p 8025:8025 -p 1025:1025 axllent/mailpit
make run
```

Open http://127.0.0.1:8000. The mailbox UI is http://localhost:8025. `DATA_MODE=saved` reads company data already fetched. A live demo sets `DATA_MODE=live`, `CREDIT_BUCKET=stage`, and `MAIL_MODE=agentmail`. Mail goes only to the allowlisted address. `make test` runs the suite in saved mode. `make demo` clears cases and keeps the saved company data and the credit ledger.

The customer file and the saved company responses are not in the git repo. They contain contact details. Tests that need them skip when the files are absent. The video is the run a judge can watch without those files.

## How it's built

Only `app/crustdata.py` calls Crustdata. Only `app/llm.py` calls a model. Only `app/mail.py` sends or reads mail. `app/rules.py` is a pure function over `policy.yaml`.

The case is a LangGraph run. The thread id is the case id. State is in `dunwisely.db`: the case, the facts, the email, an append-only ledger, and the graph checkpoints. A waiting case stops on purpose and resumes when a person approves, rejects, or records a reply.

Company checks, in order, and we stop when a rule can fire: identify the company, enrich it, then search for a current finance role. A past search runs only when the contact on file has left. Web search is used for a shutdown, and only when the saved query names that company. Headlines inside the company record are not treated as proof, because one of them is about a different company with a similar name.

The model is `gemini-3.5-flash-lite`, called over HTTP at `https://generativelanguage.googleapis.com/v1beta/openai/chat/completions`. The backup is `gemini-3.1-flash-lite`. Both were chosen because this key allows 500 requests a day on those rows. The other text rows allow 20. If both fail, the template is sent. Drafts are cached. The OpenAI Python package is not installed.

The seed lookups cost 35.73 credits. The cap in code for the core build is 3,000. A case budget is `2 + 0.5` credits per `$100` of monthly revenue, clamped between 3 and 25.

## The approaches we tried, what worked and what didn't

Rules decide. We tried the idea of letting the model pick the case type and rejected it. Two runs of the same case have to match, and a write-off has to show which fact fired. The cost is a rule table. The first matching rule wins, so a contact who left a shrinking company is handled as "contact left", not as distress.

We were going to trust a confidence score below 0.8 as the only "we are not sure" case. Identifying the name Apex returned 25 companies, and the scores we looked at were 1.0. More than one match is now unverifiable, even when every score is perfect.

We were going to read shutdowns from the news already on the company record. One Linear headline is about Linear Finance shutting down, which is a different company. Shutdown proof is a saved web search whose query contains the company name and "shut". Only one of the seed companies has that.

A webhook for inbound mail would need a public URL. Listing the inbox, or typing the reply into the case, does not. We listed the inbox once and it returned 200. We did not register a webhook.

HTMX was in the original interface plan. The console is server-rendered HTML and ordinary form posts. We did not add HTMX. Contact names are not rendered on the screen at all. The `MASK_NAMES` setting is in `.env.example` and is not read by the app.

Tremor, a forecast model, stayed off. The distress rule is the measured six-month drop.

## Demo video

One video. Record it, upload it unlisted, and put the link on this line:

**Link:** https://drive.google.com/file/d/1VXfIPqW5x1YPRqnWYqaSuq-E6u33Ne7K/view?usp=sharing

What the clip shows, in order:

1. Cases. Click **Fail payment** on Retool, $2,400. The email is on the case. Nobody approves it.
2. Click **Fail payment** on Linear, $3,200. The case stops. Approve and Reject are on the page. No email has been sent.
3. Optional, if there is time: the reply box on Retool, with "Not me, ask Meera in accounts".

Run `make demo` before recording so both buttons start from a clear case. For the live run, the badge must say Live data. Retool is the send. Linear is the hold. Judge mode on a live lookup needs a monthly amount of at least $200, and the allowlisted address.

## Libraries and assets used

Installed from `requirements.txt` into `.venv` on 19 Dec 2026:

| Package | Version |
|---|---|
| httpx | 0.28.1 |
| python-dotenv | 1.2.1 |
| pytest | 9.0.2 |
| pyyaml | 6.0.5 |
| langgraph | 1.3.5 |
| langgraph-checkpoint-sqlite | 3.2.0 |
| pydantic | 2.14.4 |
| fastapi | 0.168.3 |
| uvicorn | 0.58.0 |
| jinja2 | 3.1.6 |

Python is 3.12.13, created with `uv`. The system Python is not used.

IBM Plex Sans and IBM Plex Mono, SIL Open Font License, as `.woff2` files from Fontsource, in `static/fonts/`. The Dunwisely mark is `static/logo.svg`, drawn for this project. Tailwind CSS 4.1.17 is compiled into `static/app.css`. The local mailbox is the Docker image `axllent/mailpit`. HTMX is not used.

Planning notes in this repo were written before 11:00 AM on 19 Dec 2026, before any application code: `README_FIRST.md`, `SPEC.md`, `CONTRACTS.md`, `DECISIONS.md` (D-001 through D-013), `docs/PROJECT.md`, `docs/DATA_AND_CREDITS.md`, `docs/RUNBOOK.md`, and the skill in `.cursor/skills/dunwisely-builder/`. Code commits start after 11:00.
