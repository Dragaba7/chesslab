"""Small blocking UCI transport. Only native Stockfish visits search nodes."""
from dataclasses import dataclass, field
import queue
import subprocess
import threading
import time

from .hardware import core_path


@dataclass
class Line:
    move: str = "0000"
    cp: int = 0
    mate: int | None = None
    depth: int = 0
    nodes: int = 0
    pv: list[str] = field(default_factory=list)
    bound: bool = False
    verified: bool = False
    wdl: tuple[int, int, int] | None = None

    @property
    def value(self):
        if self.mate is not None:
            return (100000 - self.mate) if self.mate > 0 else (-100000 - self.mate)
        return self.cp

    def uci(self, multipv=None):
        score = f"mate {self.mate}" if self.mate is not None else f"cp {self.cp}"
        wdl = f" wdl {' '.join(map(str, self.wdl))}" if self.wdl else ""
        index = f" multipv {multipv}" if multipv else ""
        return f"info depth {self.depth}{index} score {score}{wdl} nodes {self.nodes} pv {' '.join(self.pv)}"


def parse_info(text):
    words = text.split()
    if len(words) < 4 or words[0] != "info" or "score" not in words or "pv" not in words:
        return None
    try:
        score = words.index("score")
        pv = words[words.index("pv") + 1:]
        kind, value = words[score + 1:score + 3]
        line = Line(move=pv[0], cp=int(value) if kind == "cp" else 0,
                    mate=int(value) if kind == "mate" else None,
                    depth=int(words[words.index("depth") + 1]) if "depth" in words else 0,
                    nodes=int(words[words.index("nodes") + 1]) if "nodes" in words else 0,
                    pv=pv, bound="lowerbound" in words or "upperbound" in words)
        index = int(words[words.index("multipv") + 1]) if "multipv" in words else 1
        if "wdl" in words:
            k = words.index("wdl")
            line.wdl = tuple(map(int, words[k + 1:k + 4]))
        return index, line
    except (ValueError, IndexError):
        return None


class Core:
    def __init__(self):
        flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        self.process = subprocess.Popen([str(core_path())], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        text=True, bufsize=1, creationflags=flags)
        self.output = queue.Queue()
        self.lock = threading.Lock()
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()
        self.send("uci")
        self.options = {}
        until = time.monotonic() + 20
        while True:
            line = self.receive(max(0.01, until - time.monotonic()))
            if line == "uciok":
                break
            if line.startswith("option name "):
                name = line[12:line.index(" type ")]
                self.options[name] = line

    def _read(self):
        for line in self.process.stdout:
            self.output.put(line.strip())
        self.output.put(None)

    def send(self, command):
        with self.lock:
            self.process.stdin.write(command + "\n")
            self.process.stdin.flush()

    def receive(self, timeout=30):
        line = self.output.get(timeout=timeout)
        if line is None:
            raise RuntimeError(f"Stockfish exited unexpectedly ({self.process.poll()})")
        if "CRITICAL ERROR" in line:
            raise RuntimeError(line)
        return line

    def configure(self, options):
        for name, value in options.items():
            if name in self.options:
                if isinstance(value, bool):
                    value = str(value).lower()
                self.send(f"setoption name {name}" + (f" value {value}" if value is not None else ""))
        self.ready()

    def ready(self):
        self.send("isready")
        while self.receive() != "readyok":
            pass

    def search(self, position, go, stop, multipv=1, roots=None, emit=None, deadline=None):
        self.send(f"setoption name MultiPV value {multipv}")
        self.send(position)
        if roots:
            go += " searchmoves " + " ".join(roots)
        self.send(go)
        lines = {}
        by_move = {}
        best = "0000"
        stopped = False
        nodes = 0
        while True:
            if not stopped and (stop.is_set() or (deadline is not None and time.monotonic() >= deadline)):
                self.send("stop")
                stopped = True
            try:
                text = self.receive(0.005)
            except queue.Empty:
                continue
            if text.startswith("bestmove "):
                best = text.split()[1]
                break
            parsed = parse_info(text)
            if parsed:
                index, line = parsed
                nodes = max(nodes, line.nodes)
                by_move[line.move] = line
                if not line.bound:
                    lines[index] = line
            if emit and text.startswith("info "):
                emit(text)
        result = sorted(lines.values(), key=lambda x: x.value, reverse=True)
        # An interrupted iteration or the native Elo limiter can select a root
        # whose exact score is unfinished. Preserve the authoritative native
        # move, never substitute the first legal move in this situation.
        if multipv == 1 and best != "0000":
            matching = next((line for line in result if line.move == best), None)
            result = [matching or by_move.get(best) or Line(move=best, pv=[best], bound=True)]
        return best, result, nodes

    def close(self):
        if self.process.poll() is None:
            try:
                self.send("quit")
                self.process.wait(timeout=3)
            except (OSError, subprocess.TimeoutExpired):
                self.process.kill()
                self.process.wait(timeout=3)
        self.process.stdin.close()
        self.process.stdout.close()

