# What we noticed

We used Crustdata on 19 Dec 2026 to decide what to do when a company's card payment fails: is the finance contact gone, is the company shrinking, did it shut down, was it bought, or can we not tell. These are the places where a careful reading of our own responses changed that decision, or would have changed it if we had trusted one field on its own.

This is not a list of everything that could be better. A note gets added only when we are sure, it matters to a decision, and we can point at the response. Hunches stay out. Personal names, emails, and phone numbers stay out.

A lot of the product did what we needed. That is at the bottom, so the notes below are read next to what held up.

## 1. Company news often matches the word, not the company

This is the one that can flip a decision.

Company enrich returns a `news` list on the company record. For a rare name it can be right. For a common word it attaches stories about something else. A check for "did they shut down?" that only reads those titles will sometimes say yes about the wrong organisation.

**Mocha (`getmocha.com`).** 19 articles came back. None of them are about the software company. They are about Mocha port in Yemen, a cat named Mocha, a sneaker colorway, a visual-effects plugin called Mocha Pro, and a snack. The same cat headline is repeated five times on 10 Jul 2026. Several Yemen headlines use the word "shutdown". If we had treated that list the way a shutdown check wants to, we would have said the software company had closed because a port in Yemen had.

**Sentry (`sentry.io`).** 100 articles. The first titles are other organisations that use the word: a Maui wildfire donation, Fairfield Sentry, Site Sentry, Space Sentry, and NVIDIA's product also called Sentry. Searching all 100 titles for "sentry.io", "error tracking", or "open source" found one article about the error-tracking product.

**The same pattern, milder, on names that mostly worked.** Linear's list is mostly the software company, and 7 of 80 titles are about linear television. Retool's list includes the real company ("Retool CEO…") and also the verb: "Microsoft retools Copilot", "Epic Games… to Retool Teams", a baseball club aiming to "retool" for 2027. Vanta's list mixes the compliance company with a different project also called Vanta (perpetual-futures headlines) and with Vanta Holdings.

**Convictional is the contrast.** Its list really does contain "Convictional to shut down" (12 Aug 2026 and 15 Aug 2026). So the field is usable when the name is distinctive. It is not safe as the only signal when the name is a normal word.

Possible reason: the articles are found by the company name as text, and there is no second check that the story is about that domain. Duplicates are kept.

What would help: prefer the company's own domain in the article, drop headlines that only share a dictionary word, and don't repeat the same headline. A shutdown or acquisition flag should not be set from a title alone when other companies share the name.

## 2. A confidence of 1.0 does not mean this is the company

We identified the name "Apex" with no domain. The response has 25 companies. Every one has `confidence_score` 1.0. They are different businesses: apexkk.com, apexspace.com, apex.it, and others. Two of the websites are not company sites at all (`linkedin.com/company/` with nothing after it, and a `linktr.ee` link). Two have no website.

The same call with a domain was precise. `retool.com` returned one company at 1.0. A batch of ten other domains (`webflow.com`, `calendly.com`, `sentry.io`, `linear.app`, `clickup.com`, `vanta.com`, `convictional.com`, `getmocha.com`, `sastrify.com`, `zluri.com`) returned one company each, also at 1.0.

Possible reason: the score says how well the text matched, and the name "Apex" matches "Apex" perfectly every time. It does not say "this is the only one" or "this is the one you meant".

What would help: when more than one company matches, say so in the score, or return a separate uniqueness flag. A cutoff like 0.8 cannot tell these apart, because nothing scored under 1.0.

## 3. A big six-month headcount change can be one jump, not a long trend

`headcount.growth_percent.six_months` is a percent. We use it. On two companies the series behind that percent does not look like a steady change.

**Webflow.** The field is **+176.4%**. The monthly counts sit around 1,623 through August 2026, then 1,847 on 2 Nov 2026, then **4,694 on 30 Nov 2026**. Almost the whole rise is that one step. We do not have an outside census, so we are not saying 4,694 is false. We are saying a reader will hear "they nearly tripled in six months", and the series says "one snapshot in November jumped".

**ClickUp.** The field is **−80.5%**, and that matches the endpoints: 7,297 on 15 Jun 2026 and 1,420 on 14 Dec 2026. The path in between is not a smooth layoff. It stays near 7,300 through 31 Aug, then 4,818 (7 Sep), 3,744 (14 Sep), back up to 5,095 (21 Sep), then 1,645 (5 Oct), then drifts to 1,420. A public roundup (InformationWeek, the 21 May 2026 entry on their 2026 layoffs page) says the CEO announced a **22%** reduction, and that the company was reported at about 1,300 to 1,500 people before that. Crustdata's June figure, which is after that announcement, is still about 7,300. The later figure, about 1,420, is close to the size in that article, but the drop in the series is in September and October, not in May.

Possible reason: the count is coming off public profiles, and a page merge, a definition change, or a correction can move it by thousands in one step. The percent then describes that step.

What would help: show the two dates behind the percent, and flag a series that jumps and bounces. A customer deciding "this company is in trouble" should not have to discover the jump themselves.

## 4. "Active" means the record is still published, not that the business is open

The docs list `basic_info.status` as `active`, `deleted`, or empty. `deleted` means Crustdata retired the record. There is no status for "shut down" or "acquired". We saw that in the data, not only in the docs.

On 19 Dec every company we enriched was `active`, including these:

| Company | Status | What else is in the same response |
|---|---|---|
| Convictional | active | `funding.acquired_by` is Carro, on 2025-01-22. News titles say it is shutting down, dated Aug 2026. Headcount is 3, down from 19 in June. |
| Sastrify | active | Acquired by Deel on 2026-05-05. |
| Zluri | active | Acquired by Infotech on 2026-10-14. |

A non-empty `acquired_by` item has `name`, `date`, `amount_usd`, and `crustdata_company_id`. `amount_usd` was empty on these three. The acquisition fact itself was filled in, and it matches the public posts we had already found. The gap is that `status` does not change when that fact is known, so anyone who only reads `status` will think the company is still operating.

Possible reason: status is the lifecycle of the database row, and the business event lives under funding and news. That split is reasonable. It is easy to misread because the word "active" sounds like "still in business".

What would help: a plain operating flag next to status, set when `acquired_by` is filled or when a shutdown is actually about that domain. Keep `active` for "we still publish this row".

## 5. People search and person lookup describe the employer differently

We searched for current finance staff by domain. The search worked: it returned people. The job object on a **search** result has `company_website` and `name`. In every search we saved, it did not have `company_website_domain`.

The job object on a **person enrich** does have `company_website_domain` (for example `retool.com` next to `https://retool.com/`).

That gap is not theoretical:

- Webflow: 5 current jobs. Four are named Webflow, and their website host is `wfl.io`, not `webflow.com`. The fifth is a different company hosted on a `webflow.io` address, which is a customer's site, not Webflow.
- ClickUp: 5 current jobs. All five are named ClickUp, and the website host is `bit.ly`.

If you take the domain you searched for and look for it in the website on the way back, Webflow and ClickUp look like they have no finance staff. The company name on the job is what actually says they work there. We had to match on the name as well as the domain.

Possible reason: the website stored for those companies is a short link, and search returns that link as-is, while enrich also resolves a bare domain. The filter accepts `company_website_domain`, so it is surprising that the search payload does not return that field.

What would help: return `company_website_domain` on search jobs, with the same meaning as on enrich. A short link can stay in `company_website`.

## 6. Live web search links back to Google, not to the article

We called web search once, query "Convictional shut down", one page, 1 credit. Nine results. Eight URLs are `www.google.com/goto…`. One is a LinkedIn post URL. The titles were useful (they really are about Convictional shutting down). The URL field is not a page you can cite or open as the article.

Possible reason: the search is fetched through Google and the redirect was not followed to the publisher.

What would help: return the publisher URL. Keep the Google link only if the real one is unknown.

## What held up

- Domain identify was one company at confidence 1.0 for all 11 domains we sent.
- Company enrich was 2 credits per company with `basic_info`, `headcount`, `funding`, and `news`. News did not add a surcharge. Nine companies were 18.0. Two were 4.0.
- A people search that returned nobody (current finance at Convictional) cost 0.
- `acquired_by` was filled, with a name and a date, for Convictional, Sastrify, and Zluri, and those match public announcements.
- Convictional's own news list does contain the real shutdown stories. The failure mode is shared names, not "news never works".
- Past-employer search for finance staff at Retool, Webflow, Calendly, and Sentry did return people who had left. We are not printing who they are or where they went.

## Keeping this file

Add a note when a saved response shows something new that would change a decision, we can point at the response, and we can say a possible reason without guessing. Rank it by how badly it misleads, not by how easy it was to find. If a later response shows we were wrong, correct the note or take it out. Do not go looking for problems on purpose.
