"""Two-stage full-strength candidate discovery and single-PV verification."""
import time

from .core import Line
from .material import trace, probes
from .policy import Candidate, rank
from .timecontrol import budget


class Monster:
    def __init__(self, core, options, emit):
        self.core, self.options, self.emit = core, options, emit
        self.last_report = {}

    def choose(self, board, position, params, stop, roots=None):
        start = time.monotonic()
        limits = budget(params, board.turn, self.options["Move Overhead"])
        deadline = start + limits.seconds if limits.seconds is not None else None
        nodes = 0
        stages = []
        cache = {}
        legal_roots = roots or [move.uci() for move in board.legal_moves]
        if not legal_roots:
            return "0000", None

        def remaining():
            return max(0, deadline - time.monotonic()) if deadline else None

        def analyse(label, fraction, multipv=1, searchmoves=None, depth_offset=0):
            nonlocal nodes
            if stop.is_set() or (deadline is not None and remaining() < 0.003):
                return []
            command = "go"
            if limits.seconds is not None:
                duration = min(limits.seconds * fraction, remaining())
                command += f" movetime {max(1, int(duration * 1000))}"
            if limits.depth is not None:
                command += f" depth {max(1, limits.depth + depth_offset)}"
            if limits.nodes is not None:
                count = min(max(1, int(limits.nodes * fraction)), max(1, limits.nodes - nodes))
                if nodes >= limits.nodes:
                    return []
                command += f" nodes {count}"
            if "mate" in params:
                command += f" mate {params['mate']}"
            if command == "go":
                command += " depth 12"
            begin = time.monotonic()
            best, lines, count = self.core.search(position, command, stop, multipv,
                                                   searchmoves or legal_roots,
                                                   emit=self.emit if label == "baseline" else None,
                                                   deadline=deadline)
            nodes += count
            stages.append({"stage": label, "seconds": round(time.monotonic() - begin, 5),
                           "nodes": count, "depths": [line.depth for line in lines],
                           "moves": [line.move for line in lines]})
            for line in lines:
                cache[line.move] = line
            return lines

        def candidate(line, discovery_depth=0):
            return Candidate(line, trace(board, line.pv), discovery_depth)

        # Fast path retains native single-PV strength when scheduling would cost too much.
        short = ((limits.seconds is not None and limits.seconds < 0.18)
                 or (limits.nodes is not None and limits.nodes < 25000)
                 or (limits.depth is not None and limits.depth < 7)
                 or self.options["Sacrifice Aggression"] == 0 or "mate" in params
                 or len(legal_roots) == 1)
        shown = max(1, min(self.options.get("MultiPV", 1), len(legal_roots)))
        if short:
            lines = analyse("baseline", 1, multipv=shown)
            chosen = candidate(lines[0]) if lines else candidate(Line(move=legal_roots[0], pv=[legal_roots[0]]))
            baseline = chosen
            verified = []
            ranked = [candidate(line) for line in lines]
        else:
            # Stage 1: reliable baseline, broad alternatives, then deliberately offered material.
            base_lines = analyse("baseline", 0.30)
            if not base_lines:
                return legal_roots[0], None
            base_line = base_lines[0]
            base_line.verified = not base_line.bound
            baseline = candidate(base_line)
            count = min(self.options["Candidate Count"], len(legal_roots))
            discovery = analyse("discovery", 0.22, count, depth_offset=-3)
            excluded = {line.move for line in discovery} | {base_line.move}
            probe_start = time.monotonic()
            offers = []
            # Expensive SEE is kept off the shortest time controls.
            if (limits.seconds is None or limits.seconds >= 0.7) and not stop.is_set():
                probe_deadline = time.monotonic() + min(0.020, (limits.seconds or 1) * 0.02)
                if deadline:
                    probe_deadline = min(probe_deadline, deadline)
                offers = probes(board, excluded, self.options["Probe Count"], probe_deadline, stop)
                offers = [move for move in offers if move in legal_roots]
            stages.append({"stage": "material_probes", "seconds": round(time.monotonic() - probe_start, 5),
                           "moves": offers})
            if offers:
                discovery += analyse("offers", 0.08, min(2, len(offers)), offers, depth_offset=-3)
            candidates = [candidate(line) for line in discovery if line.move != base_line.move]
            # Explore genuine PV investment first; root offers also earn verification.
            offers_set = set(offers)
            # Spend verification effort on near-term sacrifices, rather than ordinary moves
            # whose long PV happens to contain an unrelated exchange many moves later.
            candidates = [c for c in candidates if
                          ((c.investment.meaningful and c.investment.first_investment_ply <= 13)
                           or c.line.move in offers_set)
                          and (c.line.value >= base_line.value - 180
                               or (c.line.mate is not None and c.line.mate > 0))]
            candidates.sort(key=lambda c: (c.investment.meaningful or c.line.move in offers_set,
                                           c.investment.beauty, c.line.value), reverse=True)
            unique = {}
            for c in candidates:
                if c.line.move not in unique:
                    unique[c.line.move] = c
            promising = list(unique.values())[:self.options["Verification Candidates"]]
            fraction = (0.48 if not offers else 0.40) / (1 + len(promising))
            # Stage 2: search EACH root independently with all legal opponent replies.
            # Reverify the reference as well so comparisons use comparable effort.
            refreshed = analyse("verify_baseline", fraction)
            if refreshed:
                refreshed[0].verified = not refreshed[0].bound
                baseline = candidate(refreshed[0])
            verified = []
            for c in promising:
                lines = analyse("verify_sacrifice", fraction, searchmoves=[c.line.move])
                if lines:
                    line = lines[0]
                    # Never promote a sacrifice using a shallower or incomplete result.
                    line.verified = line.depth > c.line.depth and not line.bound
                    verified.append(candidate(line, c.line.depth))
            ranked = rank(baseline, verified, self.options, board.ply())
            chosen = ranked[0]
        elapsed = time.monotonic() - start
        chosen.line.nodes = nodes
        self.last_report = {
            "fen": board.fen(), "move": chosen.line.move,
            "baseline_move": baseline.line.move, "baseline_cp": baseline.line.cp,
            "baseline_mate": baseline.line.mate,
            "cp": chosen.line.cp, "mate": chosen.line.mate,
            "score_bound": chosen.line.bound,
            "depth": chosen.line.depth, "nodes": nodes, "seconds": round(elapsed, 5),
            "aggression": self.options["Sacrifice Aggression"],
            "config": {key: value for key, value in self.options.items()
                       if isinstance(value, (int, bool))},
            "go_parameters": params,
            "investment": chosen.investment.dictionary(),
            "verified": [{"move": c.line.move, "cp": c.line.cp, "mate": c.line.mate,
                          "depth": c.line.depth, "discovery_depth": c.discovery_depth,
                          "eligible_depth": c.line.verified,
                          "investment": c.investment.dictionary()} for c in verified],
            "stages": stages, "pv": chosen.line.pv,
        }
        if not chosen.line.bound:
            self.emit(chosen.line.uci())
        else:
            self.emit(f"info nodes {nodes} pv {' '.join(chosen.line.pv)}")
        if shown > 1:
            # Runner-up moves: this engine's own ranking first, then the best
            # remaining lines it searched, so the GUI can show its top choices.
            alternatives, seen = [], {chosen.line.move}
            pool = [c.line for c in ranked] + sorted(cache.values(), key=lambda x: x.value, reverse=True)
            for line in pool:
                if line.move not in seen and line.pv and not line.bound:
                    seen.add(line.move)
                    alternatives.append(line)
            for index, line in enumerate(alternatives[:shown - 1], start=2):
                self.emit(line.uci(index))
        self.emit(f"info string sacrifice investment_cp={chosen.investment.net} "
                  f"queen={str(chosen.investment.queen).lower()} pieces={chosen.investment.pieces} "
                  f"verified_candidates={sum(c.line.verified for c in verified)} "
                  f"total_nodes={nodes} elapsed_ms={int(elapsed * 1000)}")
        return chosen.line.move, self.last_report

