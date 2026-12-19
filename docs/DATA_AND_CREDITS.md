# Data and Credits: the customer list and the credit plan

Two goals:
1. **Every demo case is proven on real data before we go on stage.**
2. **We never run out of credits.** Every live call passes through a hard cap, and nothing is paid for twice.

---

## 1. Credit budget (15,200 on this key)

The account has **15,200** credits. The hard cap in code stays **3,000**. That is not a guess that the product needs 3,000. It is a ceiling so a loop cannot empty the account. Tremor is cut, so its 7,000 is not spent.

The **50** on the first probe was only that probe. It is spent. Headers from those calls total **7.24**. Later live work uses the buckets below, not another 50.

Prices now come from those headers, not from the docs alone:

| Call | Measured price |
|---|---|
| Company identify | 0.2 per matched identifier |
| Company enrich, including `news` | 2 per company. News added nothing on top |
| Person search with work history | 0.23 per result returned |
| Person enrich | 1 per person |

A full contact-left case, if nothing is cached: identify 0.2, enrich 2, two person searches of about 5 results (2.3), two person enriches (2). About **7 credits**. A case that also needs one web search is about **8**.

| Bucket | Cap | Planned spend, at the measured prices | What it buys |
|---|---|---|---|
| P0 exploration | 50 | 7.24, already spent | The shapes above |
| Seed building | 400 | about 80 for 15 companies | Identify 3, enrich 30, person search about 25, person enrich about 20 |
| Development | 300 | under 20 | A missed cache, not a second copy of the seed run |
| Rehearsals | 300 | about 30 | One live pass of three cases with the cache skipped. Other rehearsals use saved responses |
| Stage | 200 | about 25 | The filmed case plus two judge-mode companies |
| **Core total** | **3,000** | **about 160** | |
| Tremor | 7,000 | 0 | Cut |
| Untouched | about 12,000 | 0 | Stays on the account |

Spending the other 12,000 would mean enriching thousands of companies or turning Tremor on. Neither of those is on the demo. The same request a second time is free because the response is cached. `fresh=true` is the switch that spends again, and it is for the rehearsal and the filmed case only.

---

## 2. How credits are protected in code (`crustdata.py`)

1. **Cache first.** Every live response is saved (`saved/` + `api_cache`). The same request again is free unless `fresh=True`.
2. **Estimate before calling.** Prices come from the saved `/account/endpoints` response (fallback: the price table in PROJECT.md §6). Estimate = price × requested `limit`.
3. **Refuse if over a cap.** If `spent + estimate > cap` for the current bucket or the hard cap, raise `CreditCapReached`. Never call.
4. **Record the real cost** from the `X-Credits-Used` header in `credit_ledger` (endpoint, bucket, credits, case_id, time).
5. **Always pass a small `limit`:** person search 10, job search 20, web search 10.
6. **Tests force `DATA_MODE=saved`.** A test that tries a live call fails.
7. `make credits` prints spend by bucket and endpoint. The console's Credits page shows the same.

The current bucket is set with `CREDIT_BUCKET` (env, or a context manager in code): `explore`, `seed`, `dev`, `rehearsal`, `stage`, `tremor`.

---

## 3. The customer list: what we need

**10 demo customers, plus backups:**

| Case type | Seeds | How the seed is made true |
|---|---|---|
| `CONTACT_LEFT` | 3 | Contact on file = a real person who held a finance role at the company and **now works elsewhere** |
| `CARD_ISSUE` | 2 | Contact on file = a real person **currently** in finance there; company healthy |
| `DISTRESS` | 2 | Company headcount down sharply (≥15% in 6 months) according to Crustdata |
| `DEAD` | 1 | Crustdata status shows closed (or web evidence of a shutdown) |
| `ACQUIRED` | 1 | Status or web evidence of an acquisition |
| `UNVERIFIABLE` | 1 | Ambiguous company name, or identify confidence below the threshold |

One healthy company can supply both a `CONTACT_LEFT` seed and a `CARD_ISSUE` seed, using two different contacts.

**Stage seed.** The live `CONTACT_LEFT` demo uses a customer with MRR ≥ $2,000. At $2,400 the case budget is 14 credits, enough for company enrich plus confirming the leaver and the new finance owner. An $800 seed only has about 6 credits and can die mid-investigation as `UNVERIFIABLE`. That is correct product behaviour. It is the wrong case to put on stage. See SPEC.md, the budget formula.

---

## 4. Picking candidate companies (tonight; no code, no credits)

`seed/seed_companies.yaml` gets **2 candidates per case type** (the second is a backup). That list is filled after the API shape check, and you review it before any seed credits are spent.

**Good candidates:**
- 50–2,000 employees (small enough to search, big enough to have finance staff and data)
- Software or internet companies (best data coverage)
- A clear public website domain
- For `DEAD`, `ACQUIRED` and `DISTRESS`: a public news story from 2025–2026, with its link written in the YAML

**Avoid:**
- Giant companies (too many results, unclear finance owner)
- Tiny companies (no finance staff in the data)
- Companies with very common names (except for the `UNVERIFIABLE` seed)

---

## 5. Building the seeds on the day (P3)

Run `python -m seed.build_seed` with `CREDIT_BUCKET=seed`. Each step prints what it did and what it cost.

| Step | What | Credits |
|---|---|---|
| A. Plan | Reads the YAML and prints every planned call and the estimated total. **No calls.** You confirm before continuing | 0 |
| B. Identify | `/company/identify` for every candidate, one batched request. Records the matched company and confidence | Docs say 0.2 each. Header decides |
| C. Company facts | One batched `/company/enrich` (`basic_info`, `headcount`, `funding`, `hiring`) for all candidates | ~2–4 each (~60 for 20) |
| D. Former finance contacts | For `CONTACT_LEFT` candidates: person search for **past** finance employees (limit 10), `fields` set. Filter `past.company_website_domain` and `function_category` = `Finance` (see API_NOTES). Pick the most recent leaver. Person enrich, with experience requested, must show a different current employer | ~2.3 + 1 per company until a saved header shows a lower search price |
| E. Current finance contacts | For `CARD_ISSUE` candidates, and as the finance owner for every company: person search for current finance staff (limit 5), `fields` set | ~1.2 per company at the 0.23 docs rate |
| F. News (only if needed) | For `DEAD` and `ACQUIRED` when the status alone doesn't show it: one web search (10 results) | 1 per company |
| G. Dry run | Runs the agent on every seed in **saved mode** using the responses just captured | 0 |
| H. Report | Writes `seed/report.md`: per seed, the expected type, the key facts, the actual type, PASS/FAIL, and credits | 0 |

**Stop rules:**
- If a candidate fails, try its backup. If both fail, drop that case type from the demo and say so in the report. Never force a result.
- If the seed bucket would exceed 400, the builder stops and asks.

**You review `seed/report.md`.** Once you're happy, the builder writes `saved/private/customers.json` (the customer list) and the seed test locks it in.

**Seed acceptance test** (`tests/test_seeds.py`): runs every approved seed in saved mode and asserts the expected case type. It's part of every phase gate from P4 onward.

---

## 6. Live vs. saved during the day

| Moment | Mode | Credits |
|---|---|---|
| Building features, tests | `saved` | 0 |
| Seed building | `live`, bucket `seed` | ~150–250 |
| Full live rehearsal (once, around 16:15) | `live`, bucket `rehearsal`, `fresh=true` on 2–3 cases | ~50 |
| Other rehearsals | `saved` | 0 |
| Stage: the main case | `live`, `fresh=true` | ~10 |
| Stage: judge mode | `live` (new companies, so no cache) | ~10–20 each, case cap 25 |

`make demo` resets cases, messages and the ledger. It **keeps** `api_cache`, `saved/` and `credit_ledger`, so resetting never re-spends credits.

---

## 7. If the data doesn't cooperate

| Problem | What to do |
|---|---|
| Past-employer filter isn't supported on our key | The docs name `experience.employment_details.past.company_website_domain`. If a saved call returns 400, search current and past together and filter the rows. Confirm the leaver with person enrich |
| Person enrich can't take the identifier we have | Use the identifier type P0 confirmed. Store it in the seed |
| No "closed" status value exists | Docs list `active` and `deleted` only. `deleted` means the record was retired. Use it as a hint. Acquisition is `funding.acquired_by` or a news article. If a saved response still doesn't show a shutdown, drop `DEAD` from the demo |
| Headcount growth field missing | Docs name `headcount.growth_percent.six_months` as a percent (`-7.76` means −7.76%). If our response uses another key, write that key into API_NOTES. Do not invent a timeseries |
| Judge picks a company with no data | That's the `UNVERIFIABLE` path. It's the point of "never guess" |

---

## 8. AgentMail usage budget

- Free tier: 3 inboxes and 100 emails a day. We use **1 inbox**.
- `MAIL_DAILY_SEND_CAP=50` in code. Development uses Mailpit (unlimited, local).
- Expected AgentMail sends: ~5 in P5 checks, ~10 in rehearsals, ~6 on stage.
