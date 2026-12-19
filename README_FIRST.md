# Dunwisely: start here

This kit holds the complete plan. No code is written before the event; Cursor writes it on the day, phase by phase.

## The files and when to read them

| File | Purpose | Who reads it |
|---|---|---|
| `README_FIRST.md` | This page: the map and the first prompt | You, Cursor |
| `MISSION.md` | Live state: clock, current phase, assumptions, open loops, comprehension ledger, cut list. Overwritten as the day moves | You, Cursor |
| `DECISIONS.md` | Choices already made, and new ones as they happen. The sentence you say to a judge | You, Cursor |
| `WALKTHROUGH.md` | What each module does. Filled when the code lands, not the night before | You, Cursor |
| `docs/PROJECT.md` | What we're building and why. Stack, UI rules, demo design | You, Cursor |
| `docs/DATA_AND_CREDITS.md` | How the customer list is built and verified; the credit budget and hard caps | You, Cursor |
| `SPEC.md` | Build phases, checks for each phase, commits | Cursor |
| `CONTRACTS.md` | Exact data shapes, graph, interfaces, rules | Cursor |
| `docs/RUNBOOK.md` | The day's timeline, what to do when things break, pitch and Q&A | You |
| `seed/seed_companies.yaml` | Candidate companies. Filled after P0. You review before any seed credits | Cursor, then you |
| `.cursor/skills/dunwisely-builder/SKILL.md` | How Cursor must work with you. Canonical copy | Cursor (loaded automatically) |
| `docs/API_NOTES.md` | What the Crustdata docs and this key's dashboard say. A saved response overrides it | Cursor |
| `docs/WHAT_WE_NOTICED.md` | Ranked notes from our own responses, for a conversation with Crustdata. Add one only when we are sure | You, Cursor |
| `docs/TOOLS.md` | Library versions and the mail and credit facts already checked | Cursor |
| `docs/dunwisely_architecture.png` | Architecture diagram | Everyone |

`SKILL.md` at the repo root is a copy of the skill folder. If the two disagree, the skill folder wins.

## Setting up the repo on the day
1. Create an empty folder `dunwisely/` and copy this kit into it (keep `.cursor/skills/` as-is).
2. Open the folder in Cursor.
3. Paste the prompt below into Agent chat.

## How this day is run

The product plan is already the bet. The build does not outrun what you can defend.

- `MISSION.md` is the clock. If the chat and that file disagree, the file wins.
- Before a module is written, you hear what it will do and say what you expect. After it lands, you explain it with the file closed. Two unexplained modules stops the next phase.
- `DECISIONS.md` is where "why not the simpler thing?" already has an answer. New choices get a row when they are made.
- The 3-minute script in `docs/RUNBOOK.md` is the spec. Anything not on that path is cut before the path slips.
- `AUDIT.md` is created at the freeze (P9), not before.

## First prompt for Cursor
```
/dunwisely-builder
You are my teammate for this hackathon. Read README_FIRST.md, MISSION.md,
DECISIONS.md, docs/PROJECT.md, docs/DATA_AND_CREDITS.md, SPEC.md and CONTRACTS.md
fully before doing anything.
Then give me:
1. a 5-line summary of what we're building,
2. anything in the docs that is unclear or contradictory,
3. the plan for the current phase (files, commands, checks, estimated Crustdata credits),
4. what I should be able to explain when that phase ends.
Don't write code until I say "go".
Keep MISSION.md current. Two unexplained modules stops the build.
```

## Rules we never break
- All code is written on the day. Every library is listed in the README.
- Every Crustdata call goes through the hard credit cap. Tests never call live APIs.
- Real people found through Crustdata are never emailed.
- Each phase ends tested and committed. Finished phases are not touched without a reason.
- The build stops when two modules are still unexplained. A passing test is not the same as you owning the module.
- Submit by 5:00 PM. The repo is public. Commit history starts after 11:00 AM. `.env` and `keys` are never in it.
- The form lists the planning docs as written before building began.
