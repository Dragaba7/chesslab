"""Threaded UCI front end shared by two separately packaged executable entry points."""
import json
from pathlib import Path
import re
import sys
import threading
import time

import chess

from .core import Core
from .hardware import defaults
from .monster import Monster
from .timecontrol import parse_go


class AnyEvent:
    def __init__(self, *events):
        self.events = events

    def is_set(self):
        return any(e.is_set() for e in self.events)


class UCI:
    def __init__(self, mode, output=None):
        self.mode = mode
        self.output = output
        self.name = "Engine1700" if mode == "1700" else "SacrificeMonster"
        self.output_lock = threading.Lock()
        self.core = Core()
        self.options = defaults() | {"UCI_Chess960": False, "UCI_ShowWDL": True,
                                     "SyzygyPath": "", "SyzygyProbeDepth": 1,
                                     "SyzygyProbeLimit": 7, "Syzygy50MoveRule": True,
                                     "Log File": ""}
        # MultiPV only changes how many lines are reported; the move choice is unchanged.
        self.options["MultiPV"] = 1
        if mode == "1700":
            # Extra cores do not improve a deliberately limited opponent's target.
            self.options |= {"Threads": 1, "Hash": 128, "UCI_LimitStrength": True, "UCI_Elo": 1700}
        else:
            self.options |= {"Sacrifice Aggression": 90, "Minimum Sound Score": -30,
                             "Maximum Score Loss": 200, "Winning Score": 200,
                             "Maximum WDL Loss": 20, "Candidate Count": 6,
                             "Verification Candidates": 2, "Probe Count": 6}
        self.limits = {"MultiPV": (1, 5), "Threads": (1, 1024), "Hash": (1, 65536), "Move Overhead": (0, 5000),
                       "UCI_Elo": (1320, 3190), "Sacrifice Aggression": (0, 100),
                       "Minimum Sound Score": (-1000, 1000), "Maximum Score Loss": (0, 500),
                       "Winning Score": (50, 2000), "Maximum WDL Loss": (0, 200),
                       "Candidate Count": (2, 16), "Verification Candidates": (1, 4),
                       "Probe Count": (0, 16), "SyzygyProbeDepth": (1, 100),
                       "SyzygyProbeLimit": (0, 7)}
        # Consult the release's actual Elo bounds rather than assuming future compatibility.
        elo = self.core.options.get("UCI_Elo", "")
        m = re.search(r" min (\d+) max (\d+)", elo)
        if m:
            self.limits["UCI_Elo"] = tuple(map(int, m.groups()))
        self.board = chess.Board()
        self.position = "position startpos"
        self.stop_event = threading.Event()
        self.ponder_hit = threading.Event()
        self.worker = None
        self.running = True
        self.sync_options()

    def emit(self, line):
        with self.output_lock:
            if self.output:
                self.output(line)
            else:
                print(line, flush=True)

    def sync_options(self):
        native = {k: v for k, v in self.options.items() if k in self.core.options}
        native["Skill Level"] = 20
        if self.mode == "monster":
            native["UCI_LimitStrength"] = False
        # The supervisor accounts for overhead in its global deadline.
        if self.mode == "monster":
            native["Move Overhead"] = 0
        self.core.configure(native)

    def handshake(self):
        self.emit(f"id name {self.name} 1.0 (Stockfish 19)")
        self.emit("id author Chess Engines project / Stockfish developers")
        for name, value in self.options.items():
            if isinstance(value, bool):
                detail = f"check default {str(value).lower()}"
            elif isinstance(value, int):
                low, high = self.limits[name]
                detail = f"spin default {value} min {low} max {high}"
            else:
                detail = f"string default {value or '<empty>'}"
            self.emit(f"option name {name} type {detail}")
        self.emit("option name Clear Hash type button")
        self.emit("uciok")

    def stop(self):
        self.stop_event.set()
        if self.worker and self.worker.is_alive():
            self.worker.join(timeout=10)
            if self.worker.is_alive():
                raise RuntimeError("Search did not stop within 10 seconds")
        self.worker = None

    def setoption(self, command):
        match = re.match(r"setoption\s+name\s+(.+?)(?:\s+value\s+(.*))?$", command)
        if not match:
            raise ValueError("Invalid setoption command")
        supplied, raw = match.groups()
        names = {name.lower(): name for name in self.options}
        if supplied.lower() == "clear hash":
            self.stop()
            self.core.configure({"Clear Hash": None})
            return
        if supplied.lower() not in names:
            self.emit(f"info string Unknown option: {supplied}")
            return
        name = names[supplied.lower()]
        old = self.options[name]
        if isinstance(old, bool):
            if raw is None or raw.lower() not in ("true", "false"):
                raise ValueError(f"{name} requires true or false")
            value = raw.lower() == "true"
        elif isinstance(old, int):
            value = int(raw)
            low, high = self.limits[name]
            if not low <= value <= high:
                raise ValueError(f"{name} must be between {low} and {high}")
        else:
            value = "" if raw in (None, "<empty>") else raw
        self.stop()
        self.options[name] = value
        self.sync_options()

    def set_position(self, command):
        words = command.split()
        if len(words) < 2:
            raise ValueError("Missing position")
        if words[1] == "startpos":
            board = chess.Board(chess960=self.options["UCI_Chess960"])
            index = 2
        elif words[1] == "fen":
            if len(words) < 8:
                raise ValueError("FEN requires six fields")
            board = chess.Board(" ".join(words[2:8]), chess960=self.options["UCI_Chess960"])
            index = 8
        else:
            raise ValueError("Expected position startpos or position fen")
        if not board.is_valid():
            raise ValueError(f"Invalid board status {board.status()}")
        if len(words) > index:
            if words[index] != "moves":
                raise ValueError("Expected moves after position")
            for move in words[index + 1:]:
                board.push_uci(move)
        self.stop()
        self.board = board
        self.position = command

    def search(self, command, board, position, options):
        best = "0000"
        try:
            params, roots = parse_go(command)
            allowed = {m.uci() for m in board.legal_moves}
            # chess960's castling UCI representation is already king-to-rook.
            if roots and any(m not in allowed for m in roots):
                raise ValueError("Illegal searchmoves")
            if not allowed:
                self.emit("bestmove 0000")
                return
            best = roots[0] if roots else next(iter(board.legal_moves)).uci()
            endless = params.get("infinite") or (not any(k in params for k in
                       ("movetime", "wtime", "btime", "depth", "nodes", "mate")))
            if self.mode == "1700":
                # Keep Stockfish's native move selection AND native time manager intact.
                if "ponder" in params:
                    native_go = command.replace(" ponder", "")
                    while not self.stop_event.is_set() and not self.ponder_hit.wait(0.01):
                        pass
                    command = native_go
                if not self.stop_event.is_set():
                    # The native Elo limiter already weighs at least four root moves,
                    # so reporting three of them does not change its playing strength.
                    best, _, _ = self.core.search(position, command, self.stop_event,
                                                   multipv=options["MultiPV"], roots=None, emit=self.emit)
            else:
                monster = Monster(self.core, options, self.emit)
                if "ponder" in params:
                    interrupt = AnyEvent(self.stop_event, self.ponder_hit)
                    while not interrupt.is_set():
                        best, _ = monster.choose(board, position, {"movetime": 1000}, interrupt, roots)
                if not self.stop_event.is_set():
                    if endless:
                        # Iterative full plans keep refining candidates until explicit stop.
                        depth = params.get("depth", 10)
                        while not self.stop_event.is_set():
                            best, report = monster.choose(board, position, {"depth": depth}, self.stop_event, roots)
                            depth += 2
                            if report:
                                self.log(report, options)
                    else:
                        best, report = monster.choose(board, position, params, self.stop_event, roots)
                        if report:
                            self.log(report, options)
            if best != "0000" and best not in allowed:
                raise RuntimeError(f"Core returned illegal move {best}")
        except Exception as exc:
            self.emit(f"info string Search error: {type(exc).__name__}: {exc}")
        finally:
            # UCI requires exactly one response for each go, including immediate stop.
            if best != "0000" or list(board.legal_moves):
                self.emit(f"bestmove {best}")

    def log(self, report, options):
        if options["Log File"]:
            try:
                with Path(options["Log File"]).open("a", encoding="utf-8") as f:
                    f.write(json.dumps(report) + "\n")
            except OSError as exc:
                self.emit(f"info string Log File error: {exc}")

    def run(self, commands=None):
        try:
            for raw in (sys.stdin if commands is None else commands):
                command = raw.strip()
                if not command:
                    continue
                verb = command.split()[0]
                try:
                    if verb == "uci":
                        self.handshake()
                    elif verb == "isready":
                        self.emit("readyok")
                    elif verb == "setoption":
                        self.setoption(command)
                    elif verb == "position":
                        self.set_position(command)
                    elif verb == "ucinewgame":
                        self.stop()
                        self.core.send("ucinewgame")
                        self.core.ready()
                    elif verb == "go":
                        self.stop()
                        self.stop_event.clear()
                        self.ponder_hit.clear()
                        self.worker = threading.Thread(target=self.search,
                                                       args=(command, self.board.copy(), self.position, dict(self.options)),
                                                       daemon=True)
                        self.worker.start()
                    elif verb == "stop":
                        self.stop()
                    elif verb == "ponderhit":
                        self.ponder_hit.set()
                    elif verb == "quit":
                        self.stop()
                        break
                    elif verb == "debug":
                        pass
                except (ValueError, TypeError) as exc:
                    self.emit(f"info string Command rejected: {exc}")
        finally:
            self.stop()
            self.core.close()


def main(mode, output=None, commands=None):
    """Run the engine over stdin/stdout, or in-process with output/commands (Android app)."""
    try:
        UCI(mode, output).run(commands)
    except (OSError, RuntimeError) as exc:
        message = f"info string Startup error: {exc}"
        output(message) if output else print(message, flush=True)
        return 1
    return 0

