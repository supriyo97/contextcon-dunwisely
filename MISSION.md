# MISSION

`[P5 · one email is in Mailpit · screen not built yet]`

**Objective:** One failed B2B payment goes in and a finished result comes out: an email sent, or a case file that asks a person only because their answer changes the books. The video shows that. The repo explains it.
**Clock:** Sat 19 Dec 2026 · now 12:55 IST · features freeze 15:30 · dry run 16:15 · **submit 17:00** · top 6 at 17:45 if the video gets us there · T-4:05 to submit
**Next deadlines:** 15:30 freeze · 16:15 laptop on the front screen · 17:00 form, or we are not judged
**Sleep planned:** none.
**Current block:** C01's email is in Mailpit at http://localhost:8025. The recipient is the local sink, not a person. AgentMail is still off because `MAIL_ALLOWLIST` is empty. The screen is unbuilt. Freeze is 15:30. If we slip, judge mode and the extra screens go. The video stays. Do not run `seed.build_seed --run` again. Do not set `DATA_MODE` to live.
**Current gate:** G2 passed for one company. Retool has current finance staff and former finance staff who are now elsewhere.
**Blocked on:** nothing for the next code. `MAIL_ALLOWLIST` is empty, so real sends stay off until you name an address.
**Main thread if we drift:** P0 saved responses, then seeds, then one sent email, then the video. Do not open Tremor.

## PROHIBITED — verbatim from the event page

- All code is written on the day. Planning and design beforehand are fine.
- Open-source libraries are fine; say what you reused.

## ASSUMED — unconfirmed

- Case budget formula is `clamp(2 + 0.5 × MRR_usd/100, 3, 25)`. Correct me if that is not the formula you meant.
- Identify is 0.2 and person search with employment is 0.23 per result. Both matched `X-Credits-Used` on 19 Dec.
- `funding.acquired_by`, when set, is a list of objects with `name`, `date`, `amount_usd`, and `crustdata_company_id`. Seen for Carro, Deel, and Infotech. `amount_usd` was empty.
- Talks, lunch, and the typing challenge are skippable until the bell rings.
- Team members' Luma name, email, phone, and GitHub username are not in the repo. The form needs them.

## Committed decisions — do not relitigate

See `DECISIONS.md`.

- D-001 Rules decide. The LLM writes, reads, and extracts.
- D-002 LangGraph, one case, SQLite checkpoints, interrupt while waiting.
- D-003 FastAPI + Jinja + HTMX. Finance-tool look.
- D-004 Real companies, pretend bills, never email real people.
- D-005 Saved mode by default. Hard cap 3,000. Tremor cap separate.
- D-006 Cheapest evidence first. Stop when a rule can fire.
- D-007 Finance owner by the seniority list. Nobody found means a human.
- D-008 Tremor is cut unless the bell is early. It is not early.
- D-009 Stage `CONTACT_LEFT` seed has MRR ≥ $2,000. Do not raise the global minimum budget.
- D-010 The video is what gets us judged. It shows a finished email, then one case that stops for a person.
- D-011 A person is asked only when their answer changes the result.
- D-012 Primary model is `gemini-3.5-flash-lite`. Backup is `gemini-3.1-flash-lite` on the same key.
- D-013 App runs in `.venv`. Mailpit, if used, is Docker. No system installs.
- D-014 More than one identify match is unverifiable, even when every score is 1.0.
- D-015 Read AgentMail by listing messages. No public webhook. Send cap 50, under the free 100 a day.

## Open loops

- [x] Crustdata key and Gemini key are in `.env`. `keys` and `.env` are gitignored
- [x] Gemini models chosen from this key's limit page: `gemini-3.5-flash-lite`, backup `gemini-3.1-flash-lite`
- [x] AgentMail key is in `.env`. Sends stay off until `MAIL_ALLOWLIST` has an address (owner: Supriyo)
- [x] Seed list reviewed and fetched. 35.73 credits. Report is in `seed/report.md`, waiting for a yes before the customer file (owner: Supriyo)
- [ ] Luma name, email, phone, GitHub username for each member (owner: Supriyo, before 5:00)
- [x] First Crustdata calls saved. Headers total 7.24 / cap 50 (owner: me)
- [x] Gemini primary and backup both returned 200 after the key was replaced (owner: me)
- [x] AgentMail inbox listed, 200, 0 messages (owner: me)
- [ ] Put the address that may receive demo mail into `MAIL_ALLOWLIST` before any send (owner: Supriyo)

## Parking lot — deliberately deferred

- Tremor (P10)
- `watch/person` on close
- Inbox page, Credits page, Model page, once the header and the case detail exist
- `ACQUIRED`, if the bell is late
- Web news, if company status already shows closed
- A combined "left and distressed" case type

## Comprehension ledger

| Component | Explained back | Traced by hand | Walkthrough block |
|---|---|---|---|
| `credits.py` | pending | cap refuses at 0.1 | yes |
| `crustdata.py` | pending | identify retool.com, 1 match, 0 credits | yes |
| `db.py` | pending | one event after two inserts, amount 4900, budget 14 | yes |
| `ledger.py` | pending | update raised "ledger is append-only" | yes |
| `models.py` | pending | $2,400 → 14 credits, $800 → 6 | yes |
| `seed/build_seed.py` | pending | 10 customers, C01 Retool contact-left | yes |
| `rules.py` | pending | all 10 customers match their expected type | yes |
| `graph.py` | pending | C01 is contact-left, and the decision survives a restart | yes |
| `mail.py` | pending | a stranger is refused; Mailpit has the C01 note | yes |

Two `NO` rows on our own modules stops the next phase.

## Cut list — we are not building these

- Tremor, unless P9 is done and time is left
- Emailing anyone Crustdata found
- A React app, a multi-agent swarm, or an LLM that picks the case type
- Contact-email enrichment
- Anything not on the 3-minute script, once the clock is behind
