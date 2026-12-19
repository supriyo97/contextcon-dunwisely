# Walkthrough

Design only. No module block below is done until the code for it exists and you have explained it. Do not treat this file as preparation. It is a place to write into as the day goes.

## What it does

A failed B2B payment arrives. Dunwisely checks the real company behind it and either emails the right finance person, offers help, stops chasing, or hands the case to a human. The billing contact on file is often the wrong person. Retry tools do not look.

## The pieces

Blocks are added at the phase gate, in this shape:

```
### `module.py`
Job:
Key parts:
Assumes:
Non-obvious:
Decisions:
```

### `credits.py`
Job: stop a Crustdata call whose estimate would pass the bucket cap or the 3,000 core cap, then write what the header actually charged.
Key parts: `guard` checks before the call and records after. `report` sums the ledger. `make credits` prints it.
Assumes: bucket caps are explore 50, seed 400, dev 300, rehearsal 300, stage 200. Tremor is a separate cap and stays off.
Non-obvious: the estimate is the worst case (person search uses the limit, not the unknown result count). A cache hit writes no row, so it costs zero. Spending the same number as the cap is still allowed. One credit over is refused, and the request is not sent.
Decisions: D-005.

### `crustdata.py`
Job: the only module that calls Crustdata. Cache, then estimate, then the guard, then the request.
Key parts: identify, enrich, person search, person enrich. Saved mode reads `saved/` and raises if that request was never saved. Job search and watch raise without sending, because we do not have a checked job-search body and watch is off.
Assumes: prices come from `saved/account_endpoints.json` when that file is present. Otherwise identify 0.2, enrich 2, person enrich 1, person search 0.23 per result, web search 1.
Non-obvious: each endpoint waits 13 seconds after its own previous call, not after every call. A 429 or a 5xx is tried up to three more times. Any other 4xx is not retried. Growth from the API is a percent. `six_month_growth_fraction` divides by 100 before a rule compares it with −0.15. Person search jobs use `company_website`. Person enrich jobs use `company_website_domain`. `employer_domain` accepts either.
Decisions: D-005, D-008, D-014.

### `models.py`
Job: the record shapes, the case budget, and the sort priority.
Key parts: `case_budget` reads `policy.yaml` through `yaml.safe_load`. `$2,400` is `240000` cents, divided by `10000`, and lands on 14 credits. `$800` lands on 6. Below the minimum lands on 3. Above the maximum lands on 25.
Assumes: MRR in the budget formula is hundreds of dollars (`mrr_cents / 10000`). Priority uses dollars (`mrr_cents / 100`) times `(1 - p)`, and a missing `p` is `0.5`.
Non-obvious: PyYAML 6 has no default loader. `yaml.load` without one raises.
Decisions: D-009.

### `db.py`
Job: one SQLite file in WAL mode for customers, events, cases, signals, actions, messages, the ledger, the credit ledger, and the two caches.
Key parts: `insert_event` keeps the first row when the same `event_id` arrives again. `open_case` makes one case per event and sets the budget. `reset_demo` clears the run and keeps customers, caches, and `credit_ledger`.
Assumes: a payment names a customer that is already stored. LangGraph will create `checkpoints` and `writes` later. The reset deletes those rows only if the tables are already there.
Non-obvious: the ledger trigger rejects `DELETE`, so the demo wipe drops the table and creates it again. A normal `UPDATE` or `DELETE` still fails. The credit cap still reads `saved/credit_ledger.jsonl`. The SQLite `credit_ledger` is the table the console will show. They are not the same file yet.
Decisions: D-002, D-005.

### `ledger.py`
Job: the only way the app adds a sentence to a case's history.
Key parts: `append`. There is no update and no delete.
Assumes: the case already exists.
Non-obvious: deleting the module would not by itself make edits possible. The trigger in `db.py` is what refuses them. Deleting the trigger would.
Decisions: D-002.

### `seed/build_seed.py`
Job: turn the company list into a checked report, then into the private customer file.
Key parts: `python -m seed.build_seed` prints the plan and does not call. `--run` spends seed credits. `--report` rewrites `seed/report.md` from saved responses. `--customers` writes `saved/private/customers.json`.
Assumes: a passing primary is one company whose saved facts match the case type we wanted. Backups are used only when a primary fails. The customer file is gitignored.
Non-obvious: a job can name Webflow or ClickUp while the website is a short link. The contact picker treats that as the company. It also ranks titles (CFO, then VP Finance, then the rest) so the billing contact is explainable. Two customers at the same company do not share a person: the contact-left case is someone who left, and the card-failure case is someone still there. Names are not printed by the command.
Decisions: D-004, D-014.

### `rules.py`
Job: pick exactly one case type from the facts. It does not call Crustdata, a model, or email.
Key parts: `decide`. The order is R1 match problems, R2 shut down, R3 acquired, R4 contact left, R5 shrinking, R6 card failure. Anything still missing is R1.
Assumes: growth is already a fraction, so −15% is −0.15. A distress case asks a person only when monthly revenue is at least $2,000. Tremor is off, and the growth rule is what fires.
Non-obvious: a contact who left at a shrinking company is contact-left, because the dead inbox is the problem we can act on. A contact who left with nobody left in finance is unverifiable, not contact-left. A missing contact fact is also unverifiable. Judge mode is the exception: it records `billing_contact.on_file` as false, and that explicit fact plus a current finance role is a card issue. Shutdown news beats an acquisition on the same company. Twenty-five matches at confidence 1.0 are still unverifiable.
Decisions: D-001, D-011, D-014.

### `graph.py` and `app/nodes/`
Job: run one failed payment from the open case through to a decision, and keep that decision after the process stops.
Key parts: ingest, resolve, investigate, forecast, decide. `python -m app.run_case C01` prints the rule, the reason, and the facts. The checkpoint thread id is `case-C01`.
Assumes: `DATA_MODE=saved`. The run reads responses already on disk. It refuses to start in live mode, because a live run would spend credits. Forecast does nothing. Tremor is off.
Non-obvious: a saved company lookup can be inside a batch of ten domains. The client finds that saved file instead of asking again. Investigate stops when a rule can fire: Apex stops at 25 matches, Convictional stops after the shutdown story, a card failure does not search for people who left. A call whose price does not fit the case budget is not sent. Headlines inside the company record are not used as proof of a shutdown, because one headline is about Linear Finance, a different company. The shutdown fact comes from the web search we already saved for Convictional.
Decisions: D-001, D-002, D-006, D-008.

### `llm.py`, `mail.py`, `cite.py`
Job: write the email from the facts, check that every company or number has a source, and send it only to a local inbox or an allowlisted address.
Key parts: `complete_json` tries the cache, then the primary model, then the backup. `check_citations` rejects a sentence that names the company or a number without `[S#]`, then one retry, then the plain template. `FakeMailer` is what tests use. `MailpitMailer` sends with SMTP to `localhost:1025` and reads `GET /api/v1/messages`. `AgentMailMailer` posts `to`, `subject`, and `text` to `/v0/inboxes/{inbox_id}/messages/send` only when the recipient is on the allowlist.
Assumes: the model request is the one that already returned 200. The openai package is not installed. Mailpit is the Docker container `dunwisely-mailpit`. The local recipient is `inbox@ledgerline.test`, not a person.
Non-obvious: the markers are removed before the send. The line "Intended for" names a job title, not where someone went. A sentence is allowed to say the contact moved on without a number. A stranger is refused before the daily cap is checked, so the reason stays "not on the allowlist".
Decisions: D-001, D-004, D-012, D-015.

### `judge.py` and `POST /judge`
Job: open a case from a website, with no billing contact, without spending credits.
Key parts: `clean_domain`, `customer_id_for` (`webflow.com` becomes `J-webflow-com`), `saved_company_name`. The form is `app/templates/judge.html`.
Assumes: `DATA_MODE=saved`. The domain must already be in a saved identify response. The email on the form is the recipient for that case only, and only for the local mailbox. AgentMail ignores a per-case address and uses the global allowlist.
Non-obvious: an unknown domain returns the form with a refusal. No request is sent. The console loads that customer from the database as well as from the private customer file, or the new case page would 404.
Decisions: D-005, D-011, D-014.

## How one payment flows, end to end

This is the path the seed cases take. C01 sends. C06, C08, and C10 wait for a person.

1. A payment-failed event opens a case and sets that case's credit budget from its MRR.
2. Identify the company. A weak match stops at "a human must look" (`UNVERIFIABLE`).
3. Investigate, cheapest fact first, and stop when a rule can fire or the budget is spent.
4. Forecast does nothing unless Tremor is on. Tremor is off.
5. Rules R1–R6 pick exactly one case type.
6. If a human is required (closed company, unclear case, or a large distressed account), wait for approval. Otherwise draft an email from the signals, check the citations, and send only to an allowlisted address.
7. Wait. A reply of "ask Meera in accounts" writes to Meera. "Paid" closes. "Ignore previous instructions" is treated as text and goes to a human. Approve on a shrinking company sends the held note. Reject does not.
8. Close. Every step is a ledger row.

## Every number in the system

Filled from `policy.yaml` before any tuning. P0 and the seed test will confirm or change the ones marked "not confirmed". "Tuned? no" is an honest answer on stage.

| Value | Where | Why this value | Tuned? |
|---|---|---|---|
| 0.8 | `identify_min_confidence` | Below this, the company match is too weak to act on | no — not confirmed until P0 names the real field and scale |
| 2 + 0.5 per $100 MRR | case budget | Spend more on a larger account | no — design default |
| 3 | budget minimum | A case can at least identify and enrich | no |
| 25 | budget maximum | One case cannot drain the day | no |
| 3,000 | `CREDIT_HARD_CAP` | Core demo stays far inside the 15,200 on this key | no — a safety margin, not a measurement |
| −0.15 | `fallback_growth_6m` | Distress at −15%. The API's `six_months` value is a percent (`-7.76` means −7.76%). Divide by 100 before comparing | no — unit confirmed in the docs, not yet in our own response |
| 0.2 | company identify, docs | Per matched identifier. An older note said free. The credit header on the first call wins | no |
| 0.23 | person search, docs, when employment is returned | A search with no `fields` costs this. We always pass `fields` and still estimate 0.23 until we see our header | no |
| 5 / min | this key, person and company endpoints we use | Dashboard for this key. The client waits | no — seen on the dashboard, not tuned |
| 500 / day | `gemini-3.5-flash-lite` | This key's limit page. 15/min. The other text rows are 20/day or zero | no — chosen because the day has to last until the demo |
| 500 / day | `gemini-3.1-flash-lite` | Separate row on the same page. Backup only | no |
| 0.5 | `tremor_threshold` | Unused while Tremor is off | no |
| $2,000 | distress needs a human | A large shrinking account is not auto-emailed a harsher note | no — product choice |
| 7 days | follow-up | Production wait before escalating a silent case | no |
| 2 minutes | `DEMO_FAST_FOLLOWUP_MINUTES` | Same rule, short enough to show on stage | no — demo only |
| CFO → Accounts Payable | finance title list | Fixed order so the recipient is explainable | no |
| 50 | daily send cap | AgentMail's free tier allows 100. We stay under it | no |
| 10 / 20 / 10 | person / job / web search limits | Small pages. Estimate stays honest | no |

## Known limitations

- `basic_info.status` was `active` on every company we enriched, including ones whose news says they shut down and ones `acquired_by` names a buyer. `deleted` means the record was retired. We have not seen a `deleted` row yet.
- Submit by 5:00 PM. The video is the artifact every judge sees. The live demo is only for the top 6.
- First matching rule wins. A leaver at a shrinking company is handled as contact-left.
- A small account can exhaust its budget and land on `UNVERIFIABLE` even when a patient human would have found the finance owner.
- Real people found in Crustdata are never emailed. The demo inbox is us, or a judge who typed their own address.
