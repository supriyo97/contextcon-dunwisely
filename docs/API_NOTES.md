# API notes

What we know before the first saved response. Two sources only:

- **Docs** — [Crustdata docs](https://docs.crustdata.com), API version `2025-11-01`, read 19 Dec 2026.
- **This key** — the endpoint list in the Crustdata dashboard for the key we are using today.

Nothing here is a saved response yet. `X-Credits-Used` on the first real call overrides a price below. A field we have not seen in our own JSON is not confirmed, even if the docs name it.

## This key, from the dashboard

15,200 credits on the account.

| Endpoint | On this key | Rate limit |
|---|---|---|
| `POST /person/enrich` | yes | 5 / min |
| `POST /person/search` | yes | 5 / min |
| `POST /person/search/autocomplete` | yes | 50 / min |
| `POST /person/identify` | yes | 5 / min |
| `POST /person/contact/enrich` | yes | 15 / min |
| `POST /batch/person/contact/enrich` | yes | 5 / min |
| `POST /company/enrich` | yes | 5 / min |
| `POST /company/identify` | yes | 5 / min |
| `POST /company/search` | yes | 5 / min |
| `POST /company/search/autocomplete` | yes | 50 / min |
| `POST /job/search` | yes | 5 / min |
| `POST /web/search/live` | yes | 10 / min |
| `POST /web/enrich/live` | yes | 10 / min |
| `POST /social_post/search` | yes | 30 / min |

We do not use contact enrich, person identify, social posts, web enrich, or company search today. Contact enrich returns emails and phone numbers. We still do not email anyone found through Crustdata.

The client waits between calls so it stays under 5 per minute on person search, person enrich, company identify, and company enrich. A 429 waits and retries. It does not hammer.

## Docs: how a call is shaped

Base URL `https://api.crustdata.com`. Every request sends `authorization: Bearer <key>`, `content-type: application/json`, and `x-api-version: 2025-11-01`.

Identify and enrich take **one** identifier type per request: `domains`, `names`, `crustdata_company_ids`, or `professional_network_profile_urls`. Not a mix. Up to 25 values. The response is an array. Each item has `matched_on`, `match_type`, and `matches`. A miss is often `200` with `matches: []`, not an error. `matches[].confidence_score`: higher is better. The docs show `1.0` for a direct domain lookup. Our `0.8` cutoff stays until we see our own scores.

### Company identify — docs say it is not free

`POST /company/identify`. The docs price it at **0.2 credits per matched identifier**. An earlier note in this kit said it was free. The first call's `X-Credits-Used` decides. Until then, estimate 0.2.

### Company enrich

`POST /company/enrich`. Docs: **2 credits per company**. Omitting `fields` returns `basic_info` only. We always send `fields`.

Ask for `basic_info`, `headcount`, `funding`, and `news` on that same call. `technographics` is a **+2** add-on. Do not request it. `social_posts` is **+5**. Do not request it. The docs do not list `news` as an add-on. Confirm that with the credit header. If `news` costs extra, stop requesting it.

Headcount growth we will use:

- `headcount.growth_percent.six_months`
- The docs' example value is `-7.76`, and they call the map a percentage. So `-7.76` means down 7.76%, not down by a fraction of 7.
- Our rule threshold stays **−15%**. Store the signal as a fraction: API value / 100. Compare that with `fallback_growth_6m` (`-0.15`). Do not compare `-7.76` with `-0.15`.

Company lifecycle, from the person-search docs, which say it is the same value as `basic_info.status`:

- `active` — live company record
- `deleted` — Crustdata retired the record
- `null` — not resolved

There is no `closed` and no `acquired` status in that list. Acquisition is elsewhere: `funding.acquired_by` and `revenue.acquisition_status`. We have not seen either field in our own response. Do not invent the shape. Read whatever the first enrich actually returns, and write it under "Seen in a saved response" below.

`deleted` is a hint that the record was retired. It is not, by itself, proof the company shut down. A `DEAD` seed still needs that field or a news article, and we say which one we used.

### Person search

`POST /person/search`. Docs: **0.03 credits per result** for the base profile. Premium groups cost more. A request with **no `fields`** returns experience and education and costs **0.23 per result**. Always pass `fields`. Estimate 0.23 per result until our header shows less, because we need employment.

Past employer is filterable. Docs, not yet our response:

- Current: `experience.employment_details.current.company_website_domain` with a bare domain (`stripe.com`)
- Past: `experience.employment_details.past.company_website_domain`
- Finance as a job family: `function_category` equals `Finance`. That word is from their closed list (also Engineering, Sales, Legal, and others). A value off the list matches nobody.
- Title is free text on `current.title` or `past.title`. We still pick the finance owner by our seniority list after the results come back. `Finance` is the family, not the rank.

Filters are a JSON group: `{ "op": "and", "conditions": [ { "field", "type", "value" } ] }`. Copy the shape from the docs when writing the client. Do not invent operator names.

### Person enrich

`POST /person/enrich`. Send `professional_network_profile_urls` or `crustdata_person_ids`, not both. Max 25. Docs: **1 credit** for the base profile. The default `fields` are `basic_profile` and `social_handles` only. Current employer is not in that default. Request the experience section or we cannot tell if the contact left. The exact response path is written here after the first saved enrich.

### Web search

`POST /web/search/live`. Body uses `query`. Optional `sources` includes `news`. Docs: **1 credit per started 10 results**. No results is free. `page` above 1 with several sources is rejected. We send `page: 1` and `limit` is not the parameter name. Use a small page.

Call this only when enrich did not already answer closure or acquisition.

### Job search

On this key at 5/min. We still do not have a docs-backed request body we have checked. Do not build the jobs call until `API_NOTES` has a saved response or a docs paragraph for it. The product can decide without it.

## Gemini, from this key's limit page

Primary `gemini-3.5-flash-lite`: 15 requests/min, 250K tokens/min, 500 requests/day. Model code from the Gemini 3.5 Flash-Lite page. Structured text out. That covers an email draft, a reply label, and a news extraction.

Backup `gemini-3.1-flash-lite`: its own row, also 15/min and 500/day. Same OpenAI-compatible base URL, same key.

Rows with 20/day (3.8 Flash, 3.6 Flash, 3 Flash, Helium, Hydrogen, 2.5 Flash Lite) are not used. Rows at 0/0/0 are not available on this key. One saved JSON call to each chosen model still belongs in P0. Cache hits do not spend the daily count.

## Seen in a saved response

Called 19 Dec 2026 with this key. Credit headers sum to **7.24**. Cap for the run was 50. Files below. Person responses are in `saved/private/` and stay out of git.

| Call | Header | File |
|---|---|---|
| `GET /account/endpoints` | none | `saved/account_endpoints.json` |
| Identify `retool.com` | 0.2 | `saved/company_identify_retool.json` |
| Identify name `Apex` | 0.2 | `saved/company_identify_apex.json` |
| Enrich `retool.com` and `linear.app` with `basic_info`, `headcount`, `funding`, `news` | 4.0 | `saved/company_enrich.json` |
| Person search, current Finance at `retool.com`, limit 5 | 0.69 (3 results) | `saved/private/person_search_current.json` |
| Person search, past Finance at `retool.com`, limit 5 | 1.15 (5 results) | `saved/private/person_search_past.json` |
| Person enrich by `crustdata_person_ids` | 1.0 | `saved/private/person_enrich.json` |

`/account/endpoints` on this key agrees with the calls: identify **0.2**, company enrich **2**, person search base **0.03**, person enrich **1**. Asking for `experience` on person search costs **0.23 per result returned** (1.15 / 5, and 0.69 / 3). `news` on the enrich did not add credits: two companies were exactly 4.0.

Identify of `retool.com` returned one match, `confidence_score` **1.0**. Identify of the name `Apex` returned **25** matches, and the first five also have `confidence_score` **1.0**. A low-confidence cutoff does not catch an ambiguous name. More than one match is the signal.

Enrich `basic_info.status` is present. Both companies were `active`. Identify's smaller payload did not include status. `headcount.growth_percent.six_months` is a percent: Retool **-2.93**, Linear **-21.93**. `headcount.timeseries` is also present. `funding.acquired_by` is a list. It was empty for both. `news` is a list of articles with `article_url`, `article_title`, `article_publish_date`.

Person search filter that worked:

- `experience.employment_details.current.company_website_domain` = `retool.com`
- `experience.employment_details.current.function_category` = `Finance`
- the same two fields with `past` instead of `current`

Current search: 3 people, finance titles at Retool. Past search: 5 people whose past titles include finance roles at Retool and whose current employer is somewhere else. The past-employer filter works on this key.

Person enrich accepts `crustdata_person_ids`. The body is a list. `match_status` was `matched`. On enrich, the current job has `company_website_domain` (`retool.com` on the person we checked) and `title`.

Person search does not return `company_website_domain`. The same job has `company_website`, a full URL such as `https://retool.com/`. The filter we sent still uses `company_website_domain`. Comparing employers has to read whichever of those two fields is present. On Webflow and ClickUp the search website is a short link (`wfl.io`, `bit.ly`) while the job name is the company. Person enrich jobs do include `company_website_domain`.

`funding.acquired_by` is a list. Empty for Retool and Linear. When it is set, each item has `name`, `date`, `amount_usd`, and `crustdata_company_id`. Seen on 19 Dec: Convictional acquired by Carro on 2025-01-22, Sastrify by Deel on 2026-05-05, Zluri by Infotech on 2026-10-14. `amount_usd` was empty. `basic_info.status` was still `active` on all three.

Notes we would actually say out loud, ranked, are in `docs/WHAT_WE_NOTICED.md`. That file is the one to keep current. This file keeps the field shapes.

Gemini, after the key in `.env` was replaced: both models returned `200` and the JSON `{"ok": true}`. Primary file `saved/llm_primary.json`. Backup file `saved/llm_backup.json`. The first key had a non-ASCII dash and was rejected. This key is plain text and works. Two requests of the 500-a-day budget are spent on the primary, and one on the backup.

## AgentMail, checked against this account

The `.env` key starts with `am_` and the inbox id is an address. `GET /v0/inboxes/{inbox_id}/messages?limit=1` returned **200** and **0** messages. Saved at `saved/private/agentmail_list.json`.

What the account page shows: 3 inboxes, 3,000 emails a month, 3 GB, 100 emails a day. The docs page on rate limits says the free plan is 100 emails a day, 3 inboxes, and no monthly cap. We plan against both limits we have seen: no more than 100 sends today, and the code cap stays at 50.

Receiving mail, from the docs, three ways, all on the free plan:

| Way | Public URL | What we will do |
|---|---|---|
| Webhook | Required. They POST to us | Not for this laptop. A tunnel is another thing that can fail at 4:15 |
| WebSocket | Not required. We keep a connection open | Not the first version |
| Polling webhook | Not required. We fetch a queue through the Svix SDK | Available, free, more machinery than we need for a handful of replies |
| List messages | Not required. `GET /v0/inboxes/{inbox_id}/messages` | This is the one that already returned 200. The demo poller uses it |

`MAIL_ALLOWLIST` has one address. One send on 19 Dec returned 200 with a message id and a thread id, and the inbox list showed that message with the label `sent`. `MAIL_MODE` stays `mailpit`, so a normal case run still stays on this machine.
