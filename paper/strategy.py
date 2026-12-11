"""
paper/strategy.py: the simulated strategy's written rules (Stage 6 of docs/quant-plan.md).

SIMULATED RESEARCH ONLY (owner's decision, 2026-12-11): fake money in data/paper/, no brokerage, no real orders,
ever. Everything it shows is labelled "simulated", and it's written as "the strategy's simulated position", never
"buy X". Never in notes, the public copy or the README.

The rules are a table, like predictions.RULES, so they can be read in one place and changed only on purpose.
They were written on 2026-12-11 BEFORE the event study's results were seen (research/event_study.py), so they
aren't tuned to the past they are tested on. Change them only with a dated note here, and say whether results had
been seen.

Why these kinds: the strategy is long only (decision, Stage 6: shorting is the owner's call), so it opens a
position only on findings about insiders BUYING with their own money: several insiders buying together, or an
insider's first buy. Sales, accounting checks and the rest describe things that might matter, but don't point
up, so a long-only strategy has nothing to do with them.
"""

START_CASH = 100_000.0      # simulated dollars
SIZE = 0.05                 # each new simulated position: 5% of equity at the last close
MAX_POSITION = 0.10         # never more than 10% of equity in one company (checked when opening)
MAX_SECTOR = 0.25           # never more than 25% of equity in one sector (checked when opening)
HOLD_DAYS = 20              # trading days held, then closed at the next open
STOP = -0.15                # a close 15% or more under the entry price closes it at the next open
COMMISSION = 0.0            # dollars per fill
SLIPPAGE_BPS = 5            # each way: the fill is 0.05% worse than the open
SPREAD_BPS = 5              # half the bid-ask spread, a fixed guess for these large companies: another 0.05% each way
STRENGTHS = {"low": 1, "medium": 2, "high": 3}

# Which findings open a simulated position. Anything not listed opens nothing.
RULES = [
    {"rule": "insider_cluster", "min_strength": "medium", "side": "long",
     "why": "2+ insiders bought on the open market within 30 days"},
    {"rule": "first_buy", "min_strength": "medium", "side": "long",
     "why": "an insider's first open-market buy, by a CEO/CFO or worth $1M+"},
]


def rule_for(finding):
    """The RULES row a finding matches, or None."""
    for r in RULES:
        if finding.get("rule") == r["rule"] and STRENGTHS.get(finding.get("strength"), 0) >= STRENGTHS[r["min_strength"]]:
            return r
    return None


def cost_rate():
    """The share of a fill's price lost each way, from the written slippage and spread."""
    return (SLIPPAGE_BPS + SPREAD_BPS) / 10_000
