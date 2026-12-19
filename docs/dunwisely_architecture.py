"""
Dunwisely — architecture diagram (matplotlib).
Run: python3 dunwisely_architecture.py  ->  dunwisely_architecture.png
"""
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

W, H = 13.4, 8.6
fig, ax = plt.subplots(figsize=(W, H), dpi=300)
ax.set_xlim(0, W)
ax.set_ylim(0, H)
ax.axis('off')

FONT = 'DejaVu Sans'
NAVY, TEAL, SLATE, MUTED = '#1B365D', '#2A6F7B', '#334155', '#64748B'
BG_SOFT, BG_AGENT, BG_WHITE = '#F5F7FA', '#EEF4F6', '#FFFFFF'
AMBER, BG_AMBER = '#B45309', '#FEF3C7'
PURP, BG_PURP = '#5B21B6', '#F3EEFF'
GREEN, BG_GREEN = '#15803D', '#F0FDF4'
RED, BG_RED = '#B91C1C', '#FEF2F2'
STEEL, BG_STEEL = '#475569', '#F1F5F9'


def panel(x, y, w, h, title, fc=BG_SOFT, ec='#CBD5E1', tc=NAVY, lw=1.0, sub=None, ls='-'):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.10",
                                facecolor=fc, edgecolor=ec, linewidth=lw, linestyle=ls, zorder=1))
    ax.text(x + 0.13, y + h - 0.18, title, fontsize=7.8, fontweight='bold', color=tc, family=FONT, va='center', zorder=2)
    if sub:
        ax.text(x + 0.13, y + h - 0.38, sub, fontsize=6.2, color=MUTED, family=FONT, va='center', zorder=2)


def box(x, y, w, h, title, sub="", fc=BG_WHITE, ec=NAVY, tc=NAVY, lw=1.1, ts=7.2, ss=5.9,
        tf=0.70, sf=0.30, ls='-'):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.07",
                                facecolor=fc, edgecolor=ec, linewidth=lw, linestyle=ls, zorder=3))
    cx = x + w / 2
    if sub:
        ax.text(cx, y + h * tf, title, ha='center', va='center', fontsize=ts, fontweight='bold', color=tc, family=FONT, zorder=4)
        ax.text(cx, y + h * sf, sub, ha='center', va='center', fontsize=ss, color='#475569', family=FONT, zorder=4, linespacing=1.2)
    else:
        ax.text(cx, y + h / 2, title, ha='center', va='center', fontsize=ts, fontweight='bold', color=tc, family=FONT, zorder=4)


def chip(x, y, w, h, text, fc, ec, tc, fs=5.6):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.01,rounding_size=0.05",
                                facecolor=fc, edgecolor=ec, linewidth=0.8, zorder=5))
    ax.text(x + w / 2, y + h / 2, text, ha='center', va='center', fontsize=fs, fontweight='bold',
            color=tc, family=FONT, zorder=6, linespacing=1.15)


def arrow(x1, y1, x2, y2, color=SLATE, ls='-', lw=1.1, label="", lx=None, ly=None, fs=5.8, both=False):
    style = '<|-|>,head_length=3.6,head_width=2.2' if both else '-|>,head_length=4.0,head_width=2.5'
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=style, color=color, linestyle=ls, linewidth=lw, zorder=7))
    if label:
        ax.text((x1 + x2) / 2 if lx is None else lx, (y1 + y2) / 2 if ly is None else ly, label, ha='center', va='center',
                fontsize=fs, color=color, fontweight='bold', family=FONT, zorder=8,
                bbox=dict(boxstyle='round,pad=0.12', facecolor='white', edgecolor='none', alpha=0.95))


def path(pts, color=SLATE, ls='-', lw=1.1):
    for (x1, y1), (x2, y2) in zip(pts[:-2], pts[1:-1]):
        ax.plot([x1, x2], [y1, y2], color=color, linestyle=ls, linewidth=lw, zorder=7, solid_capstyle='round')
    arrow(*pts[-2], *pts[-1], color=color, ls=ls, lw=lw)


# ---------------------------------------------------------------- header
ax.text(0.12, H - 0.24, "DUNWISELY  ·  Architecture", fontsize=12.5, fontweight='bold', color=NAVY, family=FONT, va='center')
ax.text(0.12, H - 0.50, "A failed B2B payment  →  check what is really happening at the customer's company  →  "
        "contact the right person, offer help, stop chasing, or hand to a human  →  follow up until closed",
        fontsize=7.1, color=MUTED, family=FONT, va='center')

TOP, MID = H - 0.75, 3.60

# ---------------------------------------------------------------- triggers
panel(0.10, MID, 2.25, TOP - MID, "TRIGGERS", sub="all enter through one API")
box(0.22, 6.35, 2.01, 0.86, "Payment failed", "billing webhook\n(demo: 'fail payment' button)")
box(0.22, 5.30, 2.01, 0.86, "Judge mode", "any company domain,\nrun live on stage", fc=BG_AMBER, ec=AMBER, tc='#92400E')
box(0.22, 4.25, 2.01, 0.86, "Email reply", "AgentMail inbox ·\nresumes the waiting case")
ax.text(1.225, 3.86, "every lookup, decision and\nemail after this is live", ha='center', va='center',
        fontsize=5.9, color=MUTED, style='italic', family=FONT)

# ---------------------------------------------------------------- agent layer
AX0, AW = 2.65, 7.85
panel(AX0, MID, AW, TOP - MID, "AGENT LAYER  ·  LangGraph state graph", fc=BG_AGENT, ec=TEAL, tc=TEAL, lw=1.3,
      sub="one graph run per case  ·  state checkpointed in SQLite  ·  pauses for replies and human approval")

nw, nh, gap = 1.37, 0.78, 0.235
x0 = AX0 + 0.18
r1y, r2y = 6.30, 5.00
row1 = [("1  Ingest", "dedupe event,\nopen case", BG_WHITE, NAVY, NAVY),
        ("2  Resolve", "which company\nis this?", BG_AMBER, AMBER, '#92400E'),
        ("3  Investigate", "contact still there?\ncompany healthy?", BG_AMBER, AMBER, '#92400E'),
        ("4  Forecast", "optional:\nTremor model", BG_WHITE, STEEL, STEEL),
        ("5  Decide", "rules pick\nthe case type", BG_PURP, PURP, PURP)]
row2 = [("6  Write", "LLM drafts email,\ncitation check", BG_WHITE, NAVY, NAVY),
        ("7  Act", "send · stop\nretries · escalate", BG_GREEN, GREEN, '#166534'),
        ("8  Wait", "pause until reply\nor approval", BG_WHITE, NAVY, NAVY),
        ("9  Follow up", "LLM reads reply:\nreroute or close", BG_WHITE, NAVY, NAVY),
        ("10  Close", "closed · escalated\n· watch contact", BG_GREEN, GREEN, '#166534')]
pos = {}
for i, (t, s, fc, ec, tc) in enumerate(row1):
    x = x0 + i * (nw + gap)
    box(x, r1y, nw, nh, t, s, fc=fc, ec=ec, tc=tc, ls='--' if 'Forecast' in t else '-')
    pos[i + 1] = x
for i, (t, s, fc, ec, tc) in enumerate(row2):
    x = x0 + i * (nw + gap)
    box(x, r2y, nw, nh, t, s, fc=fc, ec=ec, tc=tc)
    pos[i + 6] = x

for i in range(1, 5):
    arrow(pos[i] + nw + 0.02, r1y + nh / 2, pos[i + 1] - 0.02, r1y + nh / 2, color=NAVY)
for i in range(6, 10):
    arrow(pos[i] + nw + 0.02, r2y + nh / 2, pos[i + 1] - 0.02, r2y + nh / 2, color=NAVY)
wrap_y = (r1y + r2y + nh) / 2
path([(pos[5] + nw / 2, r1y - 0.02), (pos[5] + nw / 2, wrap_y), (pos[6] + nw / 2, wrap_y), (pos[6] + nw / 2, r2y + nh + 0.02)], color=NAVY)
# weak match -> decide (UNVERIFIABLE)
ax.text(pos[2] + nw / 2, r1y + nh + 0.12, "weak match → straight to a human", ha='center', fontsize=5.5, color=RED,
        fontweight='bold', family=FONT, va='center')
# reroute loop 9 -> 3 (through the gap left of Investigate, avoiding Wait)
gx = pos[3] - gap / 2
path([(pos[9] + nw / 2, r2y - 0.02), (pos[9] + nw / 2, 4.62), (gx, 4.62), (gx, r1y - 0.16),
      (pos[3] + 0.30, r1y - 0.16), (pos[3] + 0.30, r1y - 0.02)], color=GREEN, ls='--')
ax.text((pos[8] + pos[9] + nw) / 2, 4.50, "\"ask Meera in accounts\" → find Meera → write again",
        ha='center', fontsize=5.7, color=GREEN, fontweight='bold', family=FONT, va='center',
        bbox=dict(boxstyle='round,pad=0.10', facecolor=BG_AGENT, edgecolor='none'))

# guardrails strip
gy = 3.72
ax.text(x0, gy + 0.36, "GUARDRAILS", fontsize=6.3, fontweight='bold', color=SLATE, family=FONT, va='center')
guards = ["credit budget per case", "unsure → human", "LLM never decides", "every fact cited", "email allowlist"]
gw = (AW - 0.36 - 4 * 0.10) / 5
for i, g in enumerate(guards):
    chip(x0 + i * (gw + 0.10), gy, gw, 0.24, g, BG_WHITE, '#CBD5E1', SLATE, fs=5.7)

# ---------------------------------------------------------------- outcomes
OX = 10.80
panel(OX, MID, 2.50, TOP - MID, "OUTCOMES", sub="what changes in the real world")
box(OX + 0.11, 6.35, 2.28, 0.86, "Email to the right person", "to the demo inbox or a judge,\nnever to real contacts",
    fc=BG_GREEN, ec=GREEN, tc='#166534', ts=6.8)
box(OX + 0.11, 5.30, 2.28, 0.86, "Human queue", "approve write-offs, unclear\nand high-value cases",
    fc=BG_RED, ec=RED, tc='#991B1B', ts=6.8)
box(OX + 0.11, 4.25, 2.28, 0.86, "Stop or soften chasing", "stop retries · offer\na cheaper plan",
    ec=NAVY, ts=6.8)
ax.text(OX + 1.25, 3.86, "produced by steps 7 and 10 ·\nevery step goes to the ledger", ha='center', va='center',
        fontsize=5.9, color=MUTED, style='italic', family=FONT)

# trigger -> ingest
arrow(2.23, 6.78, pos[1] - 0.02, r1y + 0.55, color=NAVY)
arrow(2.23, 5.73, pos[1] - 0.02, r1y + 0.35, color=AMBER, lw=1.3)
arrow(2.23, 4.68, pos[1] - 0.02, r1y + 0.15, color=NAVY, ls='--')
# act -> outcomes
arrow(pos[10] + nw + 0.02, r2y + 0.66, OX + 0.09, 6.62, color=GREEN, lw=1.1)
arrow(pos[10] + nw + 0.02, r2y + 0.42, OX + 0.09, 5.70, color=RED, lw=1.1)
arrow(pos[10] + nw + 0.02, r2y + 0.18, OX + 0.09, 4.68, color=NAVY, lw=1.1)

# ---------------------------------------------------------------- services
SY0, SY1 = 1.72, 3.30
panel(AX0, SY0, AW, SY1 - SY0, "SERVICES")
sw, sgap = 1.43, 0.165
sx0 = AX0 + 0.16
services = [("crustdata.py", "only door to Crustdata ·\ncache · hard credit cap ·\nlive / saved switch", BG_AMBER, AMBER, '#92400E', '-'),
            ("Rules engine", "policy.yaml ·\nsix case types ·\nsame answer every time", BG_PURP, PURP, PURP, '-'),
            ("LLM gateway", "write email · read reply ·\nGemini first, Groq backup ·\nJSON checked", BG_WHITE, NAVY, NAVY, '-'),
            ("Tremor", "optional ML ·\nLightGBM on headcount\nhistory · reasons", BG_WHITE, STEEL, STEEL, '--'),
            ("Mail gateway", "AgentMail (demo) · Mailpit\n(tests) · allowlist ·\ndaily send cap", BG_GREEN, GREEN, '#166534', '-')]
sxs = []
for i, (t, s, fc, ec, tc, ls) in enumerate(services):
    x = sx0 + i * (sw + sgap)
    sxs.append(x)
    box(x, SY0 + 0.12, sw, 1.05, t, s, fc=fc, ec=ec, tc=tc, ls=ls, ts=7.0, ss=5.6, tf=0.80, sf=0.38)
uses = ["resolve · investigate · reply", "decide", "write · follow up", "forecast", "act · wait"]
for x, u in zip(sxs, uses):
    arrow(x + sw / 2, MID - 0.02, x + sw / 2, SY0 + 1.19, color=MUTED, lw=1.0)
    ax.text(x + sw / 2 + 0.06, 3.45, u, ha='left', va='center', fontsize=5.2, color=MUTED, family=FONT,
            linespacing=1.1, zorder=8, bbox=dict(boxstyle='round,pad=0.06', facecolor='white', edgecolor='none', alpha=0.9))

# console + state
panel(0.10, SY0, 2.25, SY1 - SY0, "WEB CONSOLE")
box(0.22, SY0 + 0.12, 2.01, 1.05, "FastAPI + HTMX", "case queue · live agent trace ·\napprove / override ·\njudge mode · model card",
    ts=7.0, ss=5.6, tf=0.80, sf=0.38)
arrow(2.25, 2.40, AX0 - 0.02, 4.20, color=NAVY, both=True, label="start runs ·\napprovals", lx=2.50, ly=3.40, fs=5.2)
panel(OX, SY0, 2.50, SY1 - SY0, "STATE  ·  SQLite")
box(OX + 0.11, SY0 + 0.12, 2.28, 1.05, "one file: dunwisely.db", "cases · signals · actions ·\nledger (append-only) ·\nLangGraph checkpoints · API cache",
    ts=6.9, ss=5.6, tf=0.80, sf=0.38)

# ---------------------------------------------------------------- external
panel(AX0, 0.10, AW, 1.45, "EXTERNAL APIs", fc='#FFFBEB', ec='#F3D9A4', tc=AMBER)
box(AX0 + 0.14, 0.20, 4.25, 1.05, "", "", ec=AMBER)
ax.text(AX0 + 0.26, 1.10, "Crustdata", fontsize=7.2, fontweight='bold', color='#92400E', family=FONT, va='center', zorder=5)
eps = [("identify", "free"), ("company enrich", "2–4 cr"), ("person enrich", "1+ cr"), ("person search", "0.03/result"),
       ("job search", "0.03/result"), ("web search", "1 / 10 results"), ("watch person", "5 / change"), ("account", "free")]
ew, eh = 0.98, 0.34
for i, (n, c) in enumerate(eps):
    r, col = divmod(i, 4)
    chip(AX0 + 0.24 + col * (ew + 0.03), 0.62 - r * (eh + 0.04), ew, eh, f"{n}\n{c}", BG_AMBER, '#F3D9A4', '#92400E', fs=5.3)
box(AX0 + 4.54, 0.20, 1.55, 1.05, "LLM", "Gemini Flash\n(free tier, primary)\nGroq (backup)", ts=7.0, ss=5.6, tf=0.80, sf=0.38)
box(AX0 + 6.22, 0.20, 1.48, 1.05, "AgentMail", "real inbox for the\nagent · send · read\nreplies (free tier)", fc=BG_GREEN, ec=GREEN, tc='#166534',
    ts=7.0, ss=5.6, tf=0.80, sf=0.40)
for x, tx in [(sxs[0], AX0 + 2.2), (sxs[2], AX0 + 5.3), (sxs[4], AX0 + 6.96)]:
    arrow(x + sw / 2, SY0 + 0.10, tx, 1.27, color=AMBER if x == sxs[0] else (NAVY if x == sxs[2] else GREEN), lw=1.2)

# legend + production
panel(0.10, 0.10, 2.25, 1.45, "LEGEND")
for i, (ec, fc, t) in enumerate([(AMBER, BG_AMBER, "uses Crustdata"), (PURP, BG_PURP, "decision by rules"),
                                  (GREEN, BG_GREEN, "real-world action"), (RED, BG_RED, "human / stop")]):
    yy = 1.10 - i * 0.20
    ax.add_patch(FancyBboxPatch((0.24, yy - 0.065), 0.26, 0.13, boxstyle="round,pad=0.01,rounding_size=0.03",
                                facecolor=fc, edgecolor=ec, linewidth=0.9, zorder=3))
    ax.text(0.60, yy, t, fontsize=6.0, color=SLATE, family=FONT, va='center')
ax.plot([0.24, 0.50], [0.27, 0.27], color=SLATE, ls='--', lw=1.0)
ax.text(0.60, 0.27, "optional or loop", fontsize=6.0, color=SLATE, family=FONT, va='center')

panel(OX, 0.10, 2.50, 1.45, "IN PRODUCTION")
for i, s in enumerate(["SQLite → Postgres", "polling → queue (SQS / Kafka)", "cache → Redis per tenant",
                       "console → billing dashboard"]):
    ax.text(OX + 0.17, 1.07 - i * 0.22, "▪  " + s, fontsize=6.1, color=SLATE, family=FONT, va='center')

plt.savefig('dunwisely_architecture.png', dpi=300, bbox_inches='tight', facecolor='white', pad_inches=0.08)
print("Saved: dunwisely_architecture.png")
