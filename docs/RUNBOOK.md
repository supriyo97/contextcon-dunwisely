# Runbook: the day and the stage

This doc is for you, not for building. Follow it in order.

**Today is the event.** ContextCon Build, Crustdata office, Bengaluru, Saturday 19 December 2026. Prizes $4,000 / $2,000 / $500. This key has 15,200 Crustdata credits. Gemini primary is `gemini-3.5-flash-lite` (500 requests/day). Backup is `gemini-3.1-flash-lite` on the same key. AgentMail is not set up.

To be judged, all of this is true by 5:00 PM:

- The repo is public, and its commit history starts after 11:00 AM today.
- The README is in the repo, with the sections in SPEC.md P9.
- Every member's name and email match the Luma application. Phone and GitHub username too.
- The demo video is one file, open to anyone with the link. Judges review every team from that video. Check the link in a private window.
- The form says what was written before 11:00 AM. That list is the planning docs already in this folder. Leave nothing out and do not pretend the folder was empty.
- The laptop was checked at the 4:15 PM dry run on the front screen.

Rules from the event page:

- All code is written on the day. Planning and design beforehand are fine.
- Open-source libraries are fine; say what you reused.

How they score, as the person who would pay. Video and repo first. Top 6 again after the live demo. Each judge scores alone.

| Points | What they are scoring |
|---|---|
| 25 | A real request goes in and a finished result comes out. Nobody steps in on the way. A person is asked only when their answer changes the result |
| 20 | Facts and verification |
| 20 | Robustness, including a messy input or a failed call |
| 20 | Customer value and the idea |
| 15 | Demo and understanding |

People's choice is a vote among the top 6 only. Each builder votes once, for another team, on the same five things.

Live demo, only if we are in the six: 3 minutes, then 2 minutes of questions. Open with the request in the customer's words. If something breaks, say what should have happened and show the next step. HDMI and USB-C adapters are at the front.

---

## 1. Before the first line of code

**Accounts and keys** (put them in a password manager, not in chat or notes):
- [x] **Crustdata:** key is in `.env`. 15,200 credits. Do not commit `.env` or `keys`.
- [x] **Gemini:** key is in `.env`. Primary `gemini-3.5-flash-lite` (500/day). Backup `gemini-3.1-flash-lite` (its own 500/day on the dashboard). Cache every call. Do not switch to a model whose page shows 20/day.
- [x] **AgentMail:** key and inbox are in `.env`. Listing the inbox returned 200 and 0 messages. Free plan on the account page: 3 inboxes, 100 emails a day, 3,000 a month. We poll the inbox. We do not register a public webhook. `MAIL_ALLOWLIST` is still empty, so no mail can be sent yet.

**Laptop:**
- [x] Python 3.12.13 is in `.venv`, created with `uv`. System Python 3.9 is not used.
- [ ] IBM Plex Sans and IBM Plex Mono font files downloaded (Open Font License)
- [ ] htmx.min.js downloaded (record its version for the README)
- [ ] Phone hotspot works; laptop charger packed

**Data:**
- [ ] Review `seed/seed_companies.yaml` after it is filled. Do not spend seed credits before that review.
- [ ] Choose 3 well-known companies to suggest in judge mode if a judge hesitates

**Practice:**
- [ ] Read the pitch (§5) out loud twice

---

## 2. Already answered, and what is left

Docs and the dashboard already answer the morning questions. `docs/API_NOTES.md` has the detail. Still confirm each one against a saved response before the client trusts it.

- Past employer is a filter: `experience.employment_details.past.company_website_domain`. Finance is the closed value `Finance`.
- Person enrich takes a profile URL or a person id. Ask for the experience section or the current employer is missing.
- Status is `active` or `deleted`. Acquisition is a funding field, not a status.
- This key: 5 calls a minute on the person and company endpoints we use. Identify and enrich batch up to 25.
- Submit by 5:00 PM. Dry run at 4:15. Top 6 demo at 5:45, three minutes plus two.

If someone joins the team, they can take the console (P6). They do not take the defense. You still explain every part. Tremor is not a second workstream today.

---

## 3. The day's timeline

| When | What | Done when |
|---|---|---|
| Now | P0, one saved call each | API_NOTES has a "seen" section |
| Next | P1–P4 | Seeds decide correctly in saved mode |
| Then | P5 | One case reaches a sent email. Ring the bell |
| Then | P6 | The screen we will film |
| 3:30 PM | Freeze | No new behaviour |
| 3:30–4:10 | Video and README | Link opens in a private window |
| 4:15 PM | Dry run | Laptop works on the front screen |
| Before 5:00 PM | Submit | Public repo, form, video |
| 5:00–5:40 | Judges watch videos | We cannot talk to them |
| 5:45 | Top 6 | If called: 3 minutes, then 2 of questions |

**If a phase ends more than 30 minutes late, cut** (SPEC.md cut order) in that same report. Lunch, the talk, and the typing challenge wait until the bell has rung. The video is how we get into the top 6. The live demo does not replace it.

---

## 4. When something breaks

| Problem | Do this |
|---|---|
| Crustdata error or slow | Switch to `DATA_MODE=saved` for development; ask the Crustdata engineers |
| A credit cap is hit | Stop. Run `make credits`. Raise a cap only deliberately, never just to make an error go away |
| A seed fails | Use its backup candidate. If both fail, drop that case type from the demo |
| Gemini rate-limited | Cached outputs cost nothing. A failed primary call uses `gemini-3.1-flash-lite`. If both are out, the email template is used |
| Both LLMs down | Template emails (built in); reply parsing falls back to the labelled reply box |
| AgentMail email lands in spam | Ask the judge to check spam, or show the sent email in the Inbox screen |
| AgentMail is down | `MAIL_MODE=mailpit` and the labelled reply box. Say so honestly |
| Wi-Fi drops | Phone hotspot. If that fails too, Saved data mode (the badge shows it) |
| An earlier feature broke | `git diff pN-done` to see what changed; restore that module from the tag |
| Stuck for 20 minutes | Cut the feature, move on |

---

## 5. Pitch and demo

### Say these five from memory before you go on stage

File closed. If one is blank, that is the thing to fix, not the script wording.

1. The problem, one sentence, with a named user: a finance person chasing a failed B2B payment.
2. What it does, one sentence: it finds out what changed at the company, then emails the right person, offers help, or stops.
3. One number: seeds correct, out of seeds kept, and the credit cost of the case you just ran. Fill both from the rehearsal. Do not say "7 credits" unless the screen showed 7.
4. One tradeoff: rules decide, the model only writes and reads. The alternative was letting the model pick the case.
5. One weakness: name a real one from `WALKTHROUGH.md` (thin Crustdata coverage, a rule that takes the first match, a budget that stops a small account early).

**20-second pitch:**
"When a business customer's payment fails, billing systems retry the card and email the same person, often someone who has already left. Dunwisely uses Crustdata to find out what's really happening at that company: did the contact leave, is the company healthy, did it shut down? Then it contacts the right person, offers help, or stops chasing, and follows up until the case is closed. Rules make every decision, and the LLM only writes and reads the emails."

**The line to remember:** *Rules for facts. Models for forecasts. LLMs for language.*
**Why you:** "I work on churn in subscription billing. I've seen how much revenue is lost to failed payments from customers who never meant to leave."

### 3-minute script
| Time | Do | Say |
|---|---|---|
| 0:00 | Title | The problem, and why you care |
| 0:20 | Cases screen | "These are real companies. Only the billing side is pretend. Everything after the payment fails is live." |
| 0:30 | "Fail payment" on the `CONTACT_LEFT` seed with MRR ≥ $2,000 (fresh) | "The contact on file is R. M." |
| 0:35 | Activity timeline runs | "It's checking the company… the contact has moved on… it's finding the current finance owner." |
| 1:05 | Evidence and email | "Every sentence has a source. This case cost <the number on screen> credits." |
| 1:20 | `DEAD` case | "It stops chasing a company that no longer exists, and asks a person to approve the write-off." |
| 1:40 | Judge mode | "Name any company, and type your email. You're now their finance contact." |
| 2:10 | Judge replies "Not me, ask Meera in accounts" | "It reads the reply, finds Meera, and writes again." |
| 2:45 | Ledger | "Every step is recorded and auditable." |
| 2:55 | Close | "Retry tools decide when. Dunwisely decides who, and whether." |

### Before going on stage
- [ ] `make demo` done; server and poller running
- [ ] Presentation mode on (masked names, larger text)
- [ ] Live badge showing; credits screen healthy
- [ ] Mailpit not in use (`MAIL_MODE=agentmail`)
- [ ] Notifications off
- [ ] Video link already submitted, and it opens in a private window
- [ ] If the live demo breaks, say what should have happened and move to the next step
- [ ] Judge suggestion list ready

### Questions to expect
| Question | Answer |
|---|---|
| Stripe and others already retry smartly | They choose **when** to retry using payment data. We choose **who** to contact and **whether** to chase, using live company and people data. |
| Why not let the LLM decide? | Money decisions must be repeatable and auditable. Rules give the same answer every time and show why. |
| What if the contact-left signal is wrong? | It needs a different current employer in Crustdata. Uncertain cases go to a human. Nothing is written off without approval. |
| Privacy? | Contact data is used only to recover the payment. Former employees are never contacted, and the email never says where they went. |
| Cost per case? | Shown on every case. The budget scales with revenue at risk, cheapest checks first, and a hard cap protects the account. |
| Scale? | Each case is a durable graph run. In production: Postgres, a queue instead of polling, a cache per customer. |
| Why LangGraph? | Cases wait days for replies and approvals. LangGraph keeps state across pauses and restarts. |

**Avoid saying:** "AI decides," "multi-agent orchestration," and anything about Crustdata's revenue or legal matters.
