# Freeze audit

Written at the feature freeze on 19 Dec 2026, against what a judge can see. The product code stops here. Tremor stays off.

## What a judge can see without us in the room

| They look at | What is there |
|---|---|
| This file and `README.md` | The problem, the six outcomes, how to run it, and what we refused to build |
| `git log` | Commits after 11:00, tagged `p1-done` through `p8-done` |
| The console, if they are on this laptop | Cases, a sent email, a case that stops, judge mode, inbox, ledger, credits |
| The video | Not uploaded yet. Until the link is in the README, the 25-point "a finished result comes out" score depends on them running the app |

## Scored the way the form scores

**End to end (25).** A failed payment on Retool ($2,400, contact left) reaches a sent email with no approval. Linear ($3,200, shrinking) writes the note and holds it, because approve or reject changes whether the customer is chased. Apex (25 matches) sends nothing. A person is not in the path unless their answer changes the books.

**Facts (20).** Each fact on the case has an id. The email template cites those ids, and the markers are stripped before send. Identify of the name Apex is 25 companies at confidence 1.0, so the case stops. Growth from the API is a percent and is stored as a fraction before it is compared with −0.15. The seed lookups cost 35.73 credits, shown on the Credits page.

**Robustness (20).** A reply containing "ignore previous instructions" does not call the model and does not mark the invoice paid. A second note for the same case gets its own message id. A website that is not in the saved set is not looked up. A recipient who is not on the allowlist is refused before the daily cap. Tests cover these. `make test` was 63 passed at `p8-done`.

**Customer value (20).** The user is a finance person chasing a failed B2B invoice. The result is a different email, or no email, based on what changed at the company. Retry timing is not the product.

**Demo (15).** The console is the thing to film. Presentation mode is a 25% zoom. Contact names are not on the page. The video file is the missing piece.

## Gaps a judge will notice

- The video link in the README is empty until it is uploaded.
- `saved/private/` and `saved/cache/` are gitignored because they contain contact details. A clone can read the code and run the tests that do not need those files. It cannot click Fail payment until that data is present. The video has to carry the run.
- Judge mode does not call Crustdata for a new domain. The planned check was one live company. We did not spend that, so a judge who types a company we have not saved sees a refusal instead of a live lookup.
- Acquired cases stop after the news. The email is addressed to "the finance team", not to a named role, even when a finance person exists in the saved data.
- `MASK_NAMES` is in `.env.example` and is unused. Names stay off the page because the templates never print them.
- HTMX was planned and not added.
- Two early runs of the Retool case left duplicate ledger lines. The ledger is append-only, so they stay.

## Do not start after this file

Tremor, contact-email enrichment, a public mail webhook, and a live identify of a company that is not already saved.
