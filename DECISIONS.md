# DECISIONS

Append-only. Written when the choice is made. The design choices below were made before any code, on 19 Dec 2026, so they are not reconstructed on stage.

### D-001 — Rules decide. The LLM only handles language
Context: A write-off or a chase is a money decision. Two runs of the same case must match, and a judge will ask why.
Chose: `rules.py` plus `policy.yaml` pick the case type. The LLM writes the email, classifies the reply, and extracts a news fact. Every model output is checked against a schema.
How: `decide()` is pure. The write node drafts from signals only. The citation check rejects a sentence that states a number, name, date, or company without a signal. If the check still fails, the case-type template is filled from signals.
Rejected: letting the model pick the case type. Shorter to build. Impossible to defend when two runs disagree.
Cost: a rule table and a template for every case type, both kept working.
Breaks: the first matching rule wins. A contact who left a shrinking company is `CONTACT_LEFT`, not `DISTRESS`, because the dead inbox is the immediate failure and that email is a redirect, not a harsher reminder. There is no combined case type.
Defense: "Rules for facts. Models for forecasts. LLMs for language. The model never decides who gets chased."

### D-002 — One durable case, not a request
Context: A case waits for a reply or an approval. In the demo that wait is 2 minutes. In the product it is days. The process may restart.
Chose: LangGraph, SQLite checkpointer, `thread_id = case_id`, `interrupt` on the wait node.
How: The poller matches a reply by thread id, then by the subject token `[DW-<case_id>]`, and resumes the graph. An approval resumes the same way.
Rejected: one function that runs from payment to email and stops. It cannot sit still for a reply, and it forgets everything on restart.
Cost: checkpoint tables and a graph we have to be able to redraw from memory.
Breaks: if the app and the checkpointer do not share the SQLite file cleanly, a waiting case will not resume. WAL mode and one process are the mitigation. Untested until P7.
Defense: "The case has to wait for a person. The graph remembers where it stopped."

### D-003 — A server-rendered finance console
Context: The people who reach the live round, and the people's choice vote among the top 6, have to see a tool a finance team would leave open.
Chose: FastAPI, Jinja, HTMX. IBM Plex, the colour tokens in PROJECT.md §9, borders instead of shadows, no "AI" styling.
Rejected: a React SPA. More interface time, same demo.
Cost: we do not get a component kit. Every screen still needs empty, loading, and error states.
Breaks: a screen that drifts off the "Do not" list reads as a generic AI demo and undercuts the product.
Defense: "It looks like a finance tool because a finance person is the user."

### D-004 — Real companies, pretend bills, no email to real people
Context: We have no billing system. Judges can tell a fake company from a real one. Emailing a stranger found through Crustdata is not acceptable.
Chose: real company and a real person as the contact on file, chosen so the case is true by construction. Plan, MRR, and the failed payment are made up. The vendor name is fictional. Mail goes only to an allowlist. The person is shown as "Intended for", and as initials when presentation mode is on.
Rejected: fully synthetic people. The demo would be a story about data we never touched.
Cost: a private, git-ignored customer file, and a seed test that must pass before the stage.
Breaks: if Crustdata's employment data is stale, a "contact left" seed can be wrong. Uncertain matches go to a human. We do not email the person either way.
Defense: "The company is real. The bill is pretend. The person is never emailed, and the email never says where they went."

### D-005 — Saved mode by default, hard credit caps
Context: 15,200 credits on this key, one afternoon, and a video that has to finish. Running out, or paying twice for the same lookup, ends the demo.
Chose: cache first, estimate, refuse over the bucket cap and over the 3,000 core cap, then record `X-Credits-Used`. Tests force saved mode. `make demo` keeps the cache.
Rejected: calling live whenever it is convenient, and a single shared cap with Tremor. Tremor can spend thousands and must not be able to eat the demo.
Cost: a credit guard on the only module that calls Crustdata, and the discipline to wait for "go" before any live call.
Breaks: a bug that bypasses the guard. The phase gate's secret-and-test check is the backstop, not a substitute.
Defense: "Same lookup is free the second time. The cap is in code. A small account is allowed to stop early."

### D-006 — Cheapest evidence first, then stop
Context: Company enrich is about 2 credits. Person enrich is about 1 or more. Web search is for when status and headcount are not enough.
Chose: identify (free), then company enrich, then the contact, then the finance owner, then jobs, then web search only if closure, acquisition, or distress is still unclear. Stop when a rule can fire or the case budget is spent.
Rejected: fetching everything for every case. It would spend the stage budget on facts the rules do not read.
Cost: the investigate node has to know when it has enough. That logic is easy to get wrong, so the seed test is the check.
Breaks: a low-MRR case can run out before it finds a finance owner and land on `UNVERIFIABLE`. That is the product, and it is why the stage case is a larger account (D-009).
Defense: "We buy the cheapest fact that can change the decision, then we stop."

### D-007 — The finance owner is a list, not a judgement
Context: "Who should we email?" is the action. If the model picks, two runs can pick two people and we cannot say why.
Chose: current employees only, finance titles, first hit in this order: CFO, VP Finance, Head of Finance, Controller, Finance Manager, Accounts Payable.
Rejected: asking the LLM to rank the people. More flexible, not auditable.
Cost: a company whose finance lead has an odd title becomes `UNVERIFIABLE`.
Breaks: person search may not filter past employment. If P0 shows it cannot, we search with current and past and filter the rows ourselves. We do not invent a filter.
Defense: "CFO, then down the list. If nobody matches, a person gets the case. We don't guess."

### D-008 — Tremor is off the path
Context: A headcount forecast is a good story and a separate 7,000-credit project. The demo is complete without it.
Chose: node 4 is a pass-through unless `TREMOR_ENABLED` is on. Distress uses the trailing rule, growth over six months at or below −15%. Tremor is first on the cut list.
Rejected: building the model in parallel from the start. It competes with the bell.
Cost: we cannot claim a forecast on stage. We can claim a measured trailing drop, once a seed shows one.
Breaks: −15% and the optional model's −25% forward question are different numbers. Say which one fired. Do not blur them.
Defense: "The forecast is optional. Today the distress rule is the last six months of headcount, and we only keep a model if it beats that."

### D-009 — The stage contact-left case can afford its own checks
Context: Budget is `2 + 0.5` credits per `$100` of MRR, clamped between 3 and 25. Confirming a leaver and a new finance owner is on the order of 6 to 12 credits. An `$800` account has a budget of about 6.
Chose: the live `CONTACT_LEFT` button uses a seed with MRR ≥ `$2,000` (budget ≥ 12). Smaller seeds stay in the list.
Rejected: raising the minimum budget to 12 for every case. A `$300` account would cost as much to investigate as a large one, which breaks the story we want to tell.
Cost: the stage seed has to be one we actually verified, not the first name in the file.
Breaks: if every ≥ `$2,000` candidate fails the seed test, we drop that demo beat and say so. We do not force a case.
Defense: "We spend more to save more. The live case is large enough that the checks fit inside its budget. A small one is allowed to stop."

### D-010 — The video is what gets us judged
Context: Submit by 5:00 PM. From 5:00 to 5:40 the judges watch the video and open the repo. The top 6 are called at 5:45 for three minutes and two minutes of questions. People's choice is a vote inside those six.
Chose: The video shows one payment reaching a sent email, with no one clicking along the way, then one case that stops because a person has to decide. The README uses the headings the form asks for.
Rejected: Saving the proof for the live demo. Most teams never get that stage. A backup clip for Wi-Fi failure is not a substitute for the submitted video.
Cost: About forty minutes after the freeze, including a private-window check of the link. Features stop at 3:30 so that time exists.
Breaks: A video of a loading spinner, or of us narrating a case that never finishes, scores like a product that does not run.
Defense: "The email is the result. The video is the whole job, start to finish. The live round is the same path with a question at the end."

### D-011 — A person is asked only when their answer changes the result
Context: End-to-end execution is 25 of 100 points. The criterion says nobody steps in on the way, and the product asks a person only when that changes the result.
Chose: Contact-left and a healthy card failure send the email. A write-off, an unverifiable company, and a large shrinking account wait, because a yes or a no changes the books or stops us guessing.
Rejected: Sending every case to a human so the demo looks careful. That fails the 25-point criterion. Also rejected: auto-writing-off a dead company with no approval. The write-off is the decision a person has to own.
Cost: The video must include both shapes, or a judge only sees the one we filmed.
Breaks: If the main filmed case stops on "needs a human" before an email or a case file exists, we missed the criterion. The case file has to be finished before the question is asked.
Defense: "The chase goes out on its own. We stop and ask you when the next step writes off money, or when we would otherwise be guessing."

### D-012 — Use the Flash Lite model with 500 requests a day
Context: This key's limit page gives most text models 20 requests a day. A few have none. Two Lite models have 500 a day and 15 a minute. The model writes a short email, classifies a reply, and pulls a fact out of a news snippet. It does not decide the case.
Chose: Primary `gemini-3.5-flash-lite`. Backup `gemini-3.1-flash-lite` on the same key, because the page shows a separate 500 for that row. Then the case-type email template. Both ids are the model codes on the Gemini 3.5 and 3.1 Flash-Lite pages. One live JSON call in P0 still has to succeed before we trust them.
Rejected: Gemini 3.8 Flash, 3.6 Flash, 3 Flash, Helium, and Hydrogen. They are text models with quota, and that quota is 20 requests for the whole day. Ten emails plus a retry spends it before the demo. Also rejected: anything whose row is 0/0/0, the Live and image models, and the Decisions API. Groq is not set up, so it is not the backup.
Cost: A Lite model may miss a citation and force the template. That still produces an email. Burning the 20-a-day models in prompt edits would leave the demo on templates only, with no room to recover.
Breaks: If the two 500s are actually one shared pool, failover does not add budget. The dashboard shows two counters. We will see which is true if the backup is ever used. Free-tier prompts may be used by Google to improve their models, and a prompt can contain a real person's name. We still do not email that person.
Defense: "We picked the model we can still call at 5pm. The smarter rows on the page allow 20 calls a day, and the demo is not one of the first 20."

### D-013 — The app runs in a project virtualenv, not on the system Python
Context: The laptop also has other projects. A global `pip install` would change those, and a demo that only works because of a package already on the machine will fail for a judge who clones the repo.
Chose: Create `.venv` inside this repo with `uv venv` if `uv` is already installed, otherwise `python3 -m venv .venv`. Every package is installed into that environment and listed in `requirements.txt`. Mailpit, if we use it, runs in Docker (`axllent/mailpit`) so we do not install it onto the Mac. The app itself stays on the virtualenv.
Rejected: Docker for the whole app. It is isolated, and it is also another program that has to be running when the laptop is plugged into the hall screen at 4:15. Rejected: `brew install` for Python packages or Mailpit.
Cost: One extra command in the README (`source .venv/bin/activate`, or `uv run`). If Docker is not available, we skip Mailpit and use the in-memory mail mode until it is.
Breaks: If `python3` on the machine is older than 3.12, the venv is the wrong version. We check `python3 --version` before creating it and stop if it is older. We do not install a new Python onto the system to fix that.
Defense: "Nothing is installed on the machine's Python. The project carries its own environment, and the README uses only that."

### D-014 — An ambiguous company is more than one match
Context: The plan treated identify confidence below 0.8 as the unverifiable case. The first saved identify of the name Apex returned 25 companies, and the scores we looked at were 1.0.
Chose: `UNVERIFIABLE` when identify returns anything other than one company, and also when that one company's confidence is below 0.8.
Rejected: trusting the confidence cutoff on its own. Apex would have been treated as a clean match.
Cost: A judge who types a short name gets the human path, which is the behaviour we want to show.
Breaks: A real company whose domain we do not have, typed as a short name, will also take the human path. Judge mode should prefer a domain when the person has one.
Defense: "Apex matched 25 companies, all scored 1.0. We refuse to pick one."

### D-015 — Read the inbox by listing messages
Context: AgentMail's free plan, on this account's page, is 3 inboxes, 100 emails a day, 3,000 a month, and 3 GB. Webhooks, sockets, and polling webhooks are included. A normal webhook needs a public URL. This demo runs on a laptop.
Chose: `GET /v0/inboxes/{inbox_id}/messages` on a timer. That call returned 200 and an empty inbox on 19 Dec. The code will not send more than 50 messages in a day, under the 100-a-day plan limit. `MAIL_ALLOWLIST` must name every recipient. It is empty, so sends stay off.
Rejected: a webhook they POST to us. We would need a tunnel, and the tunnel is another failure at 4:15. Also rejected: their polling webhook plus the Svix SDK. It is free and needs no public URL, and it is more machinery than a handful of replies.
Cost: A reply that arrives between two polls waits a few seconds. The demo can spare that.
Breaks: If list stops returning new mail, the polling webhook is the next thing to try, not a public tunnel.
Defense: "We list the inbox. A webhook would need an address on the internet, and the laptop does not have one."

### D-016 — The demo screen is not locked to the first visual rules
Context: Section 9 and the builder skill required a 6px radius, borders instead of shadows, a sidebar, and a credits badge. On the hall screen that read as two bars and a spreadsheet.
Chose: Keep the server-rendered pages. One top bar. Cases that need a person are cards, and the agent path is one row. Shadows and a larger radius are allowed. No emoji, no "AI" badge, no contact names, and no stylesheet loaded from a CDN.
Rejected: rewriting the console as a React app this afternoon. The cases already run, and a new app would miss the dry run.
Cost: The first mock in section 9 no longer describes the screen.
Breaks: A later pass that "restores section 9" will put the sidebar and the credit counter back.
Defense: "The screen shows who I have to answer, and what the agent already did."
