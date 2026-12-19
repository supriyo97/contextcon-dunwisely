# SPEC.md: Dunwisely build plan

Build in phases. Each phase ends **tested and committed automatically** (see "Phase gate").
What and why: `docs/PROJECT.md`. Customer list and credits: `docs/DATA_AND_CREDITS.md`. Data shapes: `CONTRACTS.md`.

---

## Ground rules
1. Only `crustdata.py` calls Crustdata, only `llm.py` calls an LLM, only `mail.py` sends or reads email.
2. `DATA_MODE=saved` replays saved responses (zero credits). Everything must work in saved mode.
3. Rules decide. The LLM only writes, reads replies, and extracts facts from text.
4. Email only goes to allowlisted addresses. Tests use `MAIL_MODE=fake`.
5. Modules from finished phases are not changed unless the current phase needs it, and their tests must keep passing.
6. Python runs in `.venv` in this repo. No global `pip install`, no `sudo`. Mailpit, if used, is a Docker container, not a Homebrew package. The app is not containerized. See D-013.

## Phase gate (end of every phase)
1. `make test`: the full suite passes (from P4 onward this includes the seed acceptance test).
2. Hand-trace, once per phase: you predict one real case's outcome, then we run it. A surprise is written down before we move on.
3. Failure look: read the real output, not only the pass count. Surprises go into `WALKTHROUGH.md` limitations or `MISSION.md` open loops.
4. `WALKTHROUGH.md` block for each module this phase added. A module is not done without one.
5. Secret check: `.env` not staged; `git diff --cached` has no keys or passwords; `saved/private/` not staged.
6. `git add -A && git commit -m "pN: <what now works>" && git tag pN-done`.
7. Explain-back, file closed. Pass means you can say what calls it, what it assumes, and what breaks if we delete it. Anything weaker stays `NO` in `MISSION.md`. **Two `NO` rows and the next phase does not start.**
8. Report (template in the skill), update `MISSION.md`, and wait for "go".

Never commit failing code. Never amend, force-push, rewrite history or use `--no-verify`.

`AUDIT.md` is created at the P9 freeze, scored against what a judge can actually see. Not before.

---

## Folder layout
```
dunwisely/
  README.md  README_FIRST.md  SPEC.md  CONTRACTS.md  Makefile  requirements.txt
  MISSION.md  DECISIONS.md  WALKTHROUGH.md  AUDIT.md (created at the P9 freeze)
  .env  .env.example  .gitignore  policy.yaml
  docs/                      PROJECT.md  DATA_AND_CREDITS.md  RUNBOOK.md  API_NOTES.md (P0)
  app/
    config.py  db.py  models.py  ledger.py  credits.py
    crustdata.py  llm.py  mail.py  rules.py  graph.py
    nodes/       ingest.py resolve.py investigate.py forecast.py decide.py write.py act.py wait.py follow_up.py close.py
    prompts/     write_email.txt  parse_reply.txt  extract_news.txt
    templates_email/  one plain template per case type (fallback)
    web/  main.py  templates/  static/ (app.css, htmx.min.js, fonts/)
    tremor/      (optional) data.py features.py train.py score.py
  seed/      seed_companies.yaml  build_seed.py  report.md (generated)
  saved/     <endpoint>/<hash>.json      saved/private/ (people data, customers.json; git-ignored)
  tests/
```

## `.gitignore`
`.env`, `keys`, `*.db`, `*.db-*`, `saved/private/`, `.venv/`, `__pycache__/`, `.pytest_cache/`

`keys` is the plaintext note the keys were copied from. It stays out of git. Secrets live in `.env` only. The public repo must not contain either file.

## `.env.example`
```
CRUSTDATA_API_KEY=
CRUSTDATA_API_VERSION=2025-11-01
DATA_MODE=saved
CREDIT_HARD_CAP=3000
TREMOR_CREDIT_CAP=7000
CREDIT_BUCKET=dev

LLM_PRIMARY_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
LLM_PRIMARY_KEY=
LLM_PRIMARY_MODEL=gemini-3.5-flash-lite
LLM_BACKUP_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
LLM_BACKUP_KEY=
LLM_BACKUP_MODEL=gemini-3.1-flash-lite

MAIL_MODE=mailpit
AGENTMAIL_API_KEY=
AGENTMAIL_INBOX_ID=
MAILPIT_SMTP=localhost:1025
MAILPIT_API=http://localhost:8025
MAIL_ALLOWLIST=
MAIL_DAILY_SEND_CAP=50
MAIL_POLL_SECONDS=5

VENDOR_NAME=Ledgerline (demo vendor)
DEMO_FAST_FOLLOWUP_MINUTES=2
MASK_NAMES=0
DB_PATH=dunwisely.db
TREMOR_ENABLED=0
```
Both LLM URLs are the Gemini OpenAI-compatible endpoint. Model ids are set. P0 confirms each with one JSON call.

## `policy.yaml`
```yaml
version: 1
identify_min_confidence: 0.8      # field name and scale confirmed in P0
budget: {base: 2, per_100_mrr: 0.5, min: 3, max: 25}
distress: {tremor_threshold: 0.5, fallback_growth_6m: -0.15}
needs_human: {distress_mrr_at_least: 2000}
follow_up: {escalate_after_days: 7}
finance_titles_by_seniority: [CFO, VP Finance, Head of Finance, Controller, Finance Manager, Accounts Payable]
```

Case credit budget, in credits:

```
budget = clamp(base + per_100_mrr * (mrr_usd / 100), min, max)
```

`$2,400` MRR → `2 + 0.5 × 24 = 14`. `$800` MRR → `6`. Use dollars, not cents. The live `CONTACT_LEFT` demo uses a seed with MRR ≥ $2,000 so the budget covers company enrich plus the two person enriches. Do not raise `min` to buy that; a small account is supposed to stop early.

---

## Phases and the real clock

Submit by **5:00 PM** or we are not judged. **4:15 PM** is the dry run on the front screen. Features stop at **3:30 PM** so the video and the README exist before that dry run.

| Phase | Length | Result |
|---|---|---|
| P0 | 30 min | One saved response for identify, enrich, person search, person enrich. Notes in `docs/API_NOTES.md` |
| P1 | 30 min | Crustdata client, cache, caps, 5/min pacing |
| P2 | 20 min | Storage, models, ledger |
| P3 | 45 min | Verified customer list |
| P4 | 50 min | Rules decide every kept seed |
| P5 | 40 min | One case reaches a sent email → **ring the bell** |
| P6 | 45 min | Console enough to film: cases, one case, the email, the ledger |
| P7 | 30 min | Only if the bell rang on time. Otherwise the labelled reply box |
| P8 | if time | Judge mode. The video can use a seeded edge case instead |
| Freeze | 3:30 PM | No new behaviour |
| Video and README | 3:30–4:10 | Video shows the job finished. Link opens in a private window |
| Dry run | 4:15 PM | Laptop on the front screen |
| Submit | before 5:00 PM | Public repo, form, video link |

P10 Tremor does not start.

### P0: Environment and reality check
- `git init`, `.gitignore`, `.venv` via `uv venv` or `python3 -m venv .venv` (must be Python 3.12+), `requirements.txt`, Makefile, `config.py` (loads `.env` and fails clearly on missing keys). All commands run with `.venv` on the path.
- Mailpit, if Docker is available: `docker run` of `axllent/mailpit`. If Docker is not available, skip it and use `MAIL_MODE=fake` until it is. Do not `brew install` it.
- Manual checks, each response saved to `saved/` (`CREDIT_BUCKET=explore`, ≤ 50 credits):
  1. `GET /account/endpoints`: enabled endpoints, prices, rate limits → `saved/account_endpoints.json`
  2. `/company/identify`: one clear domain and one ambiguous name
  3. `/company/enrich` for 2 domains with `["basic_info","headcount","funding","hiring"]`
  4. `/person/search` at one company: finance titles, current and past (limit 5)
  5. `/person/enrich` for one person from that search
  6. One JSON call to each LLM provider
  7. AgentMail: create (or confirm) the inbox; send one email to your own phone address; check whether it lands in inbox or spam; reply and read it back through the API
- Write `docs/API_NOTES.md` answering the five "must be checked" questions in PROJECT.md §6, plus the AgentMail SDK calls that worked.

**Check:** API_NOTES.md is complete, with 6+ saved responses. Credits used ≤ 50.
**Commit:** `p0: environment and verified api notes`

### P1: Crustdata client and credit guard
`credits.py` (estimate, cap check, ledger, `make credits`) and `crustdata.py` (functions in CONTRACTS §4).
- Order: cache → estimate → cap check → call → save → record actual credits
- Retry 429 and 5xx up to 3 times with backoff; no retry on other 4xx
- Saved mode never touches the network

**Tests:** saved-mode parsing; cap refusal; cache hit costs zero; a live call inside tests is blocked.
**Commit:** `p1: crustdata client with credit caps`

### P2: Storage, models and ledger
`db.py` (WAL mode, tables from CONTRACTS §2), `models.py`, `ledger.py`.
**Tests:** idempotent event insert; the ledger refuses update and delete.
**Commit:** `p2: storage and ledger`

### P3: Verified customer list
`seed/build_seed.py`, following DATA_AND_CREDITS.md §5 (steps A–H). Bucket `seed`, cap 400.
- Step A prints the plan and estimated credits, then **waits for "go"**.
- The dry run (step G) can't use the agent yet, so here it checks each seed's key facts against its expected type (contact moved / still there, growth, status, news). P4 re-checks with the real agent.
- Writes `seed/report.md` and, after your approval, `saved/private/customers.json`.

**Check:** you read `seed/report.md` and approve. Credits within the cap.
**Commit:** `p3: verified customer list` (the report and code only; private data stays ignored)

### P4: Agent core
`rules.py`, `graph.py`, nodes 1–5 (4 is a pass-through), SQLite checkpointer, `thread_id = case_id`.
- Investigate: cheapest first, within budget; stops as soon as the rules can decide
- Finance owner picked by seniority (PROJECT.md §7)

**Tests:** one rules test per case type (pure); `tests/test_seeds.py` (every approved seed lands on its expected type, saved mode); budget cap; resume after restart.
**Check:** `python -m app.run_case <customer_id>` prints the decision, reason and evidence.
**Commit:** `p4: agent core`

### P5: Write, act, first end to end
`llm.py` (cache → primary → backup → raise; JSON validated), prompts, email templates, Write node with the citation check, `mail.py` (fake, mailpit, agentmail; allowlist; daily cap), Act node.
- Email wording follows PROJECT.md §5 (never reveal where a former employee went; "Intended for" line; vendor name from `.env`)

**Tests:** citation check; allowlist block; daily cap; LLM failover using a fake provider; template fallback.
**Check:** one seeded case runs end to end into Mailpit, then once with `MAIL_MODE=agentmail` to your phone. **Ring the bell.**
**Commit:** `p5: first case end to end`

### P6: Console
Write `app.css` from PROJECT.md §9 **first**, then: Cases, Case detail with live activity, Inbox, Ledger, Credits. The "Fail payment" button runs a case in the background.
**Check:** screenshots of every screen, compared with the "Do not" list; fix anything that breaks it.
**Commit:** `p6: console`

### P7: Waiting, replies and approvals
Wait node uses `interrupt`. A background poller reads AgentMail (or Mailpit) every `MAIL_POLL_SECONDS` and matches each reply to its case by thread ID (subject token `[DW-<case_id>]` as backup). Follow-up node: redirect → find the named person at the company → Write; paid → Close; other → human. Approve / Reject buttons resume approvals. Demo mode escalates after `DEMO_FAST_FOLLOWUP_MINUTES`.
**Tests:** scripted "ask Meera in accounts" reply reroutes (saved data, fake mail); an approval resumes the case; a reply containing instructions ("ignore previous instructions…") is treated as text.
**Check:** reply from your phone and watch the case reroute in the console.
**Commit:** `p7: replies and approvals` → tag `demo-safe`

### P8: Judge mode and presentation mode
- Judge mode: domain, optional MRR, judge email (allowlisted for this case only). No contact on file, so the agent checks health, finds the finance owner and classifies. Case credit cap 25.
- Presentation mode: 125% text, `MASK_NAMES=1`.
- Web news extraction for `DEAD` and `ACQUIRED` if not done yet.

**Check:** run judge mode on one new company live.
**Commit:** `p8: judge mode` → tag `demo-safe`

### P9: Video, README, submit
The README the judges open uses these headings, in this order:

1. **The problem.** Who does this work today, and who pays for it.
2. **What it does now.** The part that runs from start to finish, and where a person still steps in.
3. **What it could do next.** What we would build with more time, and why today is not the day for it.
4. **How to run it.**
5. **How it's built.** Where it calls Crustdata, where state lives, which model writes the email.
6. **The approaches we tried, what worked and what didn't.** Lift this from `DECISIONS.md`.
7. **Demo video.** The link. One video, not a folder.
8. **Libraries and assets used.**

The video is required. Judges review every team from it. Record the contact-left case reaching a sent email, then one case that stops for a person. Upload to Loom, unlisted YouTube, or Drive. Open the link in a private window before submit.

On the form, "Anything written before 11:00 AM?" is not blank. The planning docs in this kit were written before building began. Name them. Commit history itself must start after 11:00 AM.

**Commit:** `p9: demo ready` → tag `demo-safe`

### P10 (optional): Tremor
PROJECT.md §12. Bucket `tremor`, own cap. Behind `TREMOR_ENABLED`. Start only if P9 is done, or a teammate works on it in parallel from P2.

---

## Cut order if short on time

The bell (P5, one case reaches a sent email) is not on this list. Neither is the video. If a phase ends more than 30 minutes late, cut from the top in that same report.

1. P10 Tremor. Do not start it.
2. `watch_person` on close
3. Judge mode, if the video can show a seeded case we cannot verify
4. Screens that are not in the video: Model, Inbox, Credits page
5. `ACQUIRED` case type
6. Web search, if enrich already shows `deleted` or `acquired_by`
7. AgentMail reading (the labelled reply box)

## Make targets
`make setup` · `make test` · `make run` (app + poller) · `make mailpit` · `make seed` · `make demo` (reset, keep cache) · `make credits` · `make train` (optional)
