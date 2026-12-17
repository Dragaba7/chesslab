"""Objective safety gates precede every stylistic preference."""
from dataclasses import dataclass

from .core import Line
from .material import Investment


@dataclass
class Candidate:
    line: Line
    investment: Investment
    discovery_depth: int = 0


def allowed(best, candidate, options, ply=30):
    if candidate.bound or not candidate.verified:
        return False
    if best.bound:
        return candidate.mate is not None and candidate.mate > 0
    # A proven mate always dominates a numerical advantage; do not trade it for speculation.
    if best.mate is not None and best.mate > 0:
        return candidate.mate is not None and candidate.mate > 0
    if candidate.mate is not None:
        return candidate.mate > 0
    # When losing, preserve the best resistance instead of encouraging extra losses.
    if best.mate is not None or best.cp < options["Minimum Sound Score"]:
        return candidate.value >= best.value
    aggression = options["Sacrifice Aggression"] / 100
    loss = options["Maximum Score Loss"] * aggression
    floor = max(options["Minimum Sound Score"], best.cp - loss)
    if best.cp >= options["Winning Score"]:
        floor = max(floor, options["Winning Score"])
    if candidate.cp < floor:
        return False
    # WDL is calibrated by the core to the current material / ply. Bound expected-score loss too.
    if best.wdl and candidate.wdl:
        a = (best.wdl[0] + best.wdl[1] / 2) / 1000
        b = (candidate.wdl[0] + candidate.wdl[1] / 2) / 1000
        return a - b <= options["Maximum WDL Loss"] / 1000 * aggression
    return True


def select(baseline, candidates, options, ply=30):
    return rank(baseline, candidates, options, ply)[0]


def rank(baseline, candidates, options, ply=30):
    """Every eligible move, best first by the same preferences select() uses."""
    if baseline.line.bound:
        mates = [c for c in candidates if c.line.verified and not c.line.bound
                 and c.line.mate is not None and c.line.mate > 0]
        return sorted(mates, key=lambda c: c.investment.beauty, reverse=True) + [baseline]
    legal = [c for c in candidates if allowed(baseline.line, c.line, options, ply)]
    # If a verification found a new objectively best move, anchor all gates to that move.
    anchor = max([baseline] + [c for c in candidates if c.line.verified and not c.line.bound],
                 key=lambda c: c.line.value)
    if anchor.line.value > baseline.line.value:
        baseline = anchor
        legal = [c for c in candidates if allowed(anchor.line, c.line, options, ply)]
    pool = [baseline] + legal
    mates = [c for c in pool if c.line.mate is not None and c.line.mate > 0]
    aggression = options["Sacrifice Aggression"] / 100
    others = [c for c in pool if c not in mates]
    if mates:
        # All are concretely winning; favor beautiful mates, then shorter mates.
        mates.sort(key=lambda c: (aggression * c.investment.beauty, -c.line.mate), reverse=True)
    if options["Sacrifice Aggression"] == 100:
        return mates + sorted(others, key=lambda c: (c.investment.beauty, c.line.value), reverse=True)
    # With no material investment, use objective evaluation alone.
    def utility(c):
        objective = c.line.value
        if baseline.line.mate is None and baseline.line.cp >= options["Winning Score"]:
            # Once BOTH lines are decisively winning, excess centipawns should
            # not swamp a sound spectacular combination. Eligibility still
            # enforces the absolute loss ceiling and native WDL loss ceiling.
            objective = min(objective, options["Winning Score"] + 50)
        return objective + aggression * c.investment.beauty
    return mates + sorted(others, key=utility, reverse=True)

