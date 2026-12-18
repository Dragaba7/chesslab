"""Connect the GUI to the existing UCI entry points over real stdin/stdout pipes."""
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time

from engines.core import parse_info


ROOT = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]


class InProcessEngine:
    """Runs an engine's UCI loop in a thread. Used inside the Android app, where
    Python cannot start another Python interpreter as a subprocess."""

    def __init__(self, name, lines):
        from engines.uci import main
        self.commands = queue.Queue()
        mode = "1700" if name == "Engine1700" else "monster"

        def commands():
            while (command := self.commands.get()) is not None:
                yield command

        def run():
            try:
                main(mode, output=lines.put, commands=commands())
            finally:
                lines.put(None)

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

    def write(self, command):
        self.commands.put(command)

    def poll(self):
        return None if self.thread.is_alive() else 0

    def close(self, timeout=5):
        self.commands.put("quit")
        self.commands.put(None)
        self.thread.join(timeout)


class EngineBridge:
    def __init__(self, name):
        self.lines = queue.Queue()
        self.settings = {}
        if os.environ.get("CHESSLAB_INPROCESS"):
            self.process = InProcessEngine(name, self.lines)
        else:
            command = [str(ROOT / (name + (".exe" if os.name == "nt" else "")))] if getattr(sys, "frozen", False) else [sys.executable, "-u", str(ROOT / (name + ".py"))]
            flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
            self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=subprocess.DEVNULL, text=True, bufsize=1,
                                            creationflags=flags, cwd=ROOT)
            threading.Thread(target=self._read, daemon=True).start()
        try:
            self.send("uci")
            self.until("uciok", 20)
        except Exception:
            self.close()
            raise

    def _read(self):
        for line in self.process.stdout:
            self.lines.put(line.strip())
        self.lines.put(None)

    def send(self, command):
        if isinstance(self.process, InProcessEngine):
            self.process.write(command)
            return
        self.process.stdin.write(command + "\n")
        self.process.stdin.flush()

    def receive(self, timeout=20):
        line = self.lines.get(timeout=timeout)
        if line is None:
            raise RuntimeError("The chess engine closed unexpectedly. Try calculating again.")
        return line

    def until(self, prefix, timeout=20):
        end = time.monotonic() + timeout
        while True:
            line = self.receive(max(.01, end - time.monotonic()))
            if line.startswith(prefix):
                return line

    def configure(self, settings):
        for key, value in settings.items():
            if self.settings.get(key) != value:
                value_text = str(value).lower() if isinstance(value, bool) else str(value)
                self.send(f"setoption name {key} value {value_text}")
                self.settings[key] = value
        self.send("isready")
        self.until("readyok")

    def search(self, position, seconds, stopped, update):
        self.send(position)
        self.send(f"go movetime {int(seconds * 1000)}")
        sent_stop = False
        end = time.monotonic() + seconds + 12
        while True:
            if stopped.is_set() and not sent_stop:
                self.send("stop")
                sent_stop = True
            if time.monotonic() > end:
                raise RuntimeError("Engine response timed out. Please try a shorter calculation.")
            try:
                text = self.receive(.025)
            except queue.Empty:
                continue
            if text.startswith("info string Search error:") or text.startswith("info string Startup error:"):
                raise RuntimeError(text.removeprefix("info string "))
            if text.startswith("bestmove "):
                return text.split()[1]
            if text.startswith("info "):
                update(text, parse_info(text))

    def close(self):
        if isinstance(self.process, InProcessEngine):
            self.process.close()
            return
        if self.process.poll() is None:
            try:
                self.send("quit")
                self.process.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                self.process.kill()
                self.process.wait(timeout=3)
        self.process.stdin.close()
        self.process.stdout.close()

