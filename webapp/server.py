"""Loopback-only, dependency-light web app. All chess calculation stays native."""
import argparse
import io
import json
import logging
import mimetypes
import os
from pathlib import Path
import pkgutil
import platform
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
import webbrowser
from urllib.request import build_opener, ProxyHandler, Request, urlopen

import chess
import chess.pgn
import psutil

from engines.core import Core
from engines.hardware import defaults
from .bridge import EngineBridge, ROOT

STATIC = Path(getattr(sys, "_MEIPASS", ROOT)) / "webapp/static"
# Written by the GitHub build of the desktop app: {"build": run number, "repo": "owner/name"}.
BUILD_FILE = Path(getattr(sys, "_MEIPASS", ROOT)) / "webapp/build.json"
ENGINES = ("Engine1700", "SacrificeMonster")
EXAMPLES = [
    {"name": "Opera game", "description": "A queen for checkmate", "fen": "4kb1r/p2n1ppp/4q3/4p1B1/4P3/1Q6/PPP2PPP/2KR4 w k - 0 16"},
    {"name": "The Immortal", "description": "Give a rook. Keep the attack.", "fen": "rnb1k1nr/p2p1ppp/3B4/1p1N1N1P/4P1P1/3P1Q2/PqP5/R4Kb1 w kq - 0 19"},
    {"name": "Petrosian's exchange", "description": "Compensation beyond material", "fen": "3rq1k1/4rppp/2n3b1/pp2P3/2pP1QB1/P1P1R3/1B4PP/4R1K1 b - - 3 25"},
]


def hardware():
    name = platform.processor() or "Local CPU"
    if os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                name = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        except OSError:
            pass
    return {"name": name, "logical": os.cpu_count() or 1,
            "physical": psutil.cpu_count(logical=False) or 1,
            "ram_gb": round(psutil.virtual_memory().total / 2**30, 1),
            "defaults": defaults()}


def parse_position(data, require_valid=False):
    fen = data.get("root_fen", data.get("fen", chess.STARTING_FEN))
    if not isinstance(fen, str) or len(fen) > 300:
        raise ValueError("Enter a complete FEN position.")
    board = chess.Board(fen)
    board.castling_rights = board.clean_castling_rights()
    root_fen = board.fen(en_passant="fen")
    moves = data.get("moves", [])
    if not isinstance(moves, list) or len(moves) > 2000:
        raise ValueError("Move history is too long.")
    for uci in moves:
        if not isinstance(uci, str) or len(uci) > 5:
            raise ValueError("Invalid move in the game history.")
        move = board.parse_uci(uci)
        if move not in board.legal_moves or not board.is_valid():
            raise ValueError(f"Illegal move in this position: {uci}")
        board.push(move)
    if require_valid and not board.is_valid():
        raise ValueError(validity_message(board))
    return board, root_fen


def validity_message(board):
    if len(board.pieces(chess.KING, chess.WHITE)) != 1 or len(board.pieces(chess.KING, chess.BLACK)) != 1:
        return "Place exactly one white king and one black king before calculating."
    if board.status() & chess.STATUS_OPPOSITE_CHECK:
        return "The side that just moved cannot leave its own king in check. Check the active color."
    if board.status() & chess.STATUS_PAWNS_ON_BACKRANK:
        return "Pawns cannot be placed on the first or eighth rank."
    if board.status() & chess.STATUS_INVALID_EP_SQUARE:
        return "The en passant target is not valid for this position. Edit the FEN or clear that field."
    return "This position is not legal yet. Check the pieces and active color."


def position_data(board, root_fen):
    valid = board.is_valid()
    legal = []
    if valid:
        for move in board.legal_moves:
            legal.append({"uci": move.uci(), "from": chess.square_name(move.from_square),
                          "to": chess.square_name(move.to_square), "promotion": chess.piece_symbol(move.promotion) if move.promotion else None,
                          "san": board.san(move), "capture": board.is_capture(move)})
    replay = board.root()
    history = []
    for move in board.move_stack:
        history.append({"uci": move.uci(), "san": replay.san(move),
                        "color": "w" if replay.turn else "b", "number": replay.fullmove_number})
        replay.push(move)
    ended = valid and board.is_game_over()
    if not valid:
        status = validity_message(board)
    elif board.is_checkmate():
        status = f"Checkmate · {'Black' if board.turn else 'White'} wins"
    elif board.is_stalemate():
        status = "Draw by stalemate"
    elif ended:
        status = "Draw · " + board.outcome().termination.name.lower().replace("_", " ")
    elif board.is_check():
        status = f"{'White' if board.turn else 'Black'} is in check"
    else:
        status = f"{'White' if board.turn else 'Black'} to move"
    game = chess.pgn.Game.from_board(board)
    if ended:
        game.headers["Result"] = board.result()
    return {"root_fen": root_fen, "fen": board.fen(en_passant="fen"),
            "moves": [m.uci() for m in board.move_stack], "history": history,
            "pieces": {chess.square_name(s): p.symbol() for s, p in board.piece_map().items()},
            "legal_moves": legal, "turn": "w" if board.turn else "b", "valid": valid,
            "check": chess.square_name(board.king(board.turn)) if valid and board.is_check() else None,
            "game_over": ended, "status": status, "pgn": str(game)}


def san_variation(board, moves):
    b = board.copy()
    result = []
    for uci in moves[:24]:
        try:
            move = b.parse_uci(uci)
            if move not in b.legal_moves:
                break
            result.append({"uci": uci, "san": b.san(move), "number": b.fullmove_number,
                           "color": "w" if b.turn else "b"})
            b.push(move)
        except ValueError:
            break
    return result


class Job:
    def __init__(self, board, root_fen, data, settings):
        self.id = secrets.token_urlsafe(16)
        self.board, self.root_fen, self.settings = board, root_fen, settings
        self.engine = data["engine"]
        self.seconds = float(data.get("seconds", 3))
        self.stopped = threading.Event()
        self.lock = threading.Lock()
        self.created = time.monotonic()
        self.result = {"id": self.id, "state": "pending", "engine": self.engine,
                       "fen": board.fen(), "seconds_requested": self.seconds, "depth": 0,
                       "nodes": 0, "cp": None, "mate": None, "wdl": None, "pv": [],
                       "best_move": None, "best_san": None, "investment": None, "lines": []}
        self.lines = {}

    def snapshot(self):
        with self.lock:
            return dict(self.result, elapsed=round(time.monotonic() - self.created, 2) if self.result["state"] in ("running", "pending") else self.result.get("elapsed", 0))

    def update(self, text, parsed):
        with self.lock:
            if parsed:
                index, line = parsed
                if not line.bound:
                    self.lines[index] = {"multipv": index, "depth": line.depth,
                                         "cp": line.cp if line.mate is None else None, "mate": line.mate,
                                         "pv": san_variation(self.board, line.pv[:12])}
                    self.result["lines"] = [self.lines[k] for k in sorted(self.lines) if k <= 3]
                if index == 1:
                    self.result.update(depth=line.depth, nodes=line.nodes, cp=line.cp if line.mate is None else None,
                                       mate=line.mate, wdl=line.wdl, pv=san_variation(self.board, line.pv))
            elif text.startswith("info nodes ") and " pv " in text:
                self.result.update(cp=None, mate=None, wdl=None,
                                   pv=san_variation(self.board, text.split(" pv ", 1)[1].split()))
            if text.startswith("info string sacrifice "):
                parts = dict(part.split("=", 1) for part in text.split()[3:] if "=" in part)
                self.result["investment"] = {"net": int(parts.get("investment_cp", 0)),
                                              "queen": parts.get("queen") == "true",
                                              "pieces": int(parts.get("pieces", 0)),
                                              "verified": int(parts.get("verified_candidates", 0))}
                self.result["nodes"] = int(parts.get("total_nodes", self.result["nodes"]))


class Evaluator:
    """A small separate Stockfish that keeps the evaluation bar current after every move."""

    def __init__(self):
        self.core = None
        self.lock = threading.Lock()
        self.cancel = threading.Event()

    def evaluate(self, board, root_fen, seconds=0.6):
        self.cancel.set()  # a newer position makes any older evaluation pointless
        with self.lock:
            self.cancel = stop = threading.Event()
            if self.core is None or self.core.process.poll() is not None:
                self.core = Core()
                self.core.configure({"Threads": 1, "Hash": 16, "UCI_ShowWDL": True})
            moves = " ".join(m.uci() for m in board.move_stack)
            position = "position fen " + root_fen + (" moves " + moves if moves else "")
            _, lines, _ = self.core.search(position, f"go movetime {int(seconds * 1000)}", stop)
            line = lines[0] if lines else None
            return {"fen": board.fen(en_passant="fen"), "stale": stop.is_set(),
                    "cp": None if line is None or line.mate is not None else line.cp,
                    "mate": None if line is None else line.mate,
                    "wdl": None if line is None else line.wdl,
                    "depth": 0 if line is None else line.depth}

    def close(self):
        self.cancel.set()
        with self.lock:
            if self.core:
                self.core.close()
                self.core = None


class Application:
    def __init__(self):
        self.token = secrets.token_urlsafe(32)
        self.hardware = hardware()
        self.jobs = {}
        self.lock = threading.Lock()
        self.engine_lock = threading.Lock()
        self.bridge = None
        self.bridge_name = None
        self.closed = False
        self.evaluator = Evaluator()

    def settings(self, data):
        if data.get("engine") not in ENGINES:
            raise ValueError("Choose Engine1700 or SacrificeMonster.")
        seconds = float(data.get("seconds", 3))
        if not .1 <= seconds <= 120:
            raise ValueError("Calculation time must be between 0.1 and 120 seconds.")
        limited = data["engine"] == "Engine1700"
        settings = {"Threads": 1 if limited else self.hardware["defaults"]["Threads"],
                    "Hash": 128 if limited else self.hardware["defaults"]["Hash"]}
        for key, field, high in (("Threads", "threads", self.hardware["logical"]),
                                  ("Hash", "hash", min(8192, int(psutil.virtual_memory().total / 2**20 / 3)))):
            value = data.get(field, "auto")
            if value != "auto":
                value = int(value)
                if not 1 <= value <= high:
                    raise ValueError(f"{key} must be between 1 and {high}.")
                settings[key] = value
        if limited:
            elo = int(data.get("elo", 1700))
            if not 1320 <= elo <= 3190:
                raise ValueError("Elo must be between 1320 and 3190.")
            settings.update({"UCI_LimitStrength": True, "UCI_Elo": elo})
        else:
            aggression = int(data.get("aggression", 90))
            if not 0 <= aggression <= 100:
                raise ValueError("Sacrifice aggression must be between 0 and 100.")
            settings["Sacrifice Aggression"] = aggression
        settings["MultiPV"] = 3
        return settings

    def start(self, data):
        board, root_fen = parse_position(data, require_valid=True)
        if board.is_game_over():
            raise ValueError("This game has ended. Set up another position to calculate.")
        settings = self.settings(data)
        with self.lock:
            if self.closed:
                raise ValueError("Chess Lab is closing.")
            for job in self.jobs.values():
                if job.result["state"] in ("pending", "running"):
                    job.stopped.set()
            done = [key for key, job in self.jobs.items() if job.result["state"] not in ("pending", "running")]
            for key in done[:-12]:
                del self.jobs[key]
            job = Job(board, root_fen, data, settings)
            self.jobs[job.id] = job
        threading.Thread(target=self._run, args=(job,), daemon=True).start()
        return job.snapshot()

    def _run(self, job):
        try:
            with self.engine_lock:
                if job.stopped.is_set():
                    with job.lock:
                        job.result.update(state="cancelled", elapsed=round(time.monotonic() - job.created, 2))
                    return
                with job.lock:
                    job.result["state"] = "running"
                if self.bridge and (self.bridge_name != job.engine or self.bridge.process.poll() is not None):
                    self.bridge.close()
                    self.bridge = None
                if self.bridge is None:
                    self.bridge = EngineBridge(job.engine)
                    self.bridge_name = job.engine
                self.bridge.configure(job.settings)
                moves = " ".join(m.uci() for m in job.board.move_stack)
                position = "position fen " + job.root_fen + (" moves " + moves if moves else "")
                best = self.bridge.search(position, job.seconds, job.stopped, job.update)
                move = job.board.parse_uci(best)
                if move not in job.board.legal_moves:
                    raise RuntimeError("The engine did not return a legal move.")
                with job.lock:
                    if not job.result["pv"] or job.result["pv"][0]["uci"] != best:
                        # Elo-limited play can choose a weaker move than the displayed native PV.
                        job.result.update(cp=None, mate=None, wdl=None, pv=san_variation(job.board, [best]))
                    job.result.update(state="cancelled" if job.stopped.is_set() else "completed",
                                      best_move=best, best_san=job.board.san(move),
                                      elapsed=round(time.monotonic() - job.created, 2))
        except Exception:
            logging.exception("Chess calculation failed")
            with job.lock:
                job.result.update(state="error", error="The engine could not complete this calculation. Check that the full app folder is present, then try again.",
                                  elapsed=round(time.monotonic() - job.created, 2))
            with self.engine_lock:
                if self.bridge:
                    self.bridge.close()
                    self.bridge = None

    def close(self):
        self.evaluator.close()
        with self.lock:
            self.closed = True
            jobs = list(self.jobs.values())
        for job in jobs:
            job.stopped.set()
        with self.engine_lock:
            if self.bridge:
                self.bridge.close()
                self.bridge = None


_update_cache = {"time": 0, "value": {"available": False}}


def update_info():
    """Newest desktop release on GitHub, checked at most once an hour."""
    try:
        build = json.loads(BUILD_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"available": False}
    if time.monotonic() - _update_cache["time"] < 3600 and _update_cache["time"]:
        return _update_cache["value"]
    value = {"available": False, "current": build["build"]}
    try:
        request = Request(f"https://api.github.com/repos/{build['repo']}/releases/latest",
                          headers={"Accept": "application/vnd.github+json", "User-Agent": "ChessLab"})
        with urlopen(request, timeout=6) as response:
            release = json.load(response)
        latest = int("".join(c for c in release.get("tag_name", "") if c.isdigit()) or 0)
        url = next((a["browser_download_url"] for a in release.get("assets", [])
                    if a["name"].endswith("Windows-x64.zip")), None)
        value.update(available=bool(url) and latest > build["build"], latest=latest, url=url,
                     notes=release.get("body", ""))
    except (OSError, ValueError, KeyError):
        pass  # offline: try again on the next start
    _update_cache.update(time=time.monotonic(), value=value)
    return value


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, app):
        super().__init__(address, Handler)
        self.app = app


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send(self, status, body, kind="application/json; charset=utf-8"):
        if kind.startswith("application/json"):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'self'")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def local_request(self):
        port = self.server.server_port
        allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if self.headers.get("Host") not in allowed:
            return False
        origin = self.headers.get("Origin")
        return not origin or origin in {"http://" + host for host in allowed}

    def do_GET(self):
        if not self.local_request():
            return self.send(403, {"error": "Local requests only."})
        path = urlsplit(self.path).path
        if path == "/api/config":
            return self.send(200, {"app": "Chess Lab", "version": "1.0", "token": self.server.app.token,
                                   "hardware": self.server.app.hardware, "start_fen": chess.STARTING_FEN,
                                   "engines": ENGINES, "examples": EXAMPLES,
                                   "embedded": bool(os.environ.get("CHESSLAB_EMBEDDED"))})
        if path == "/api/update":
            return self.send(200, update_info())
        if path.startswith("/api/analysis/"):
            job = self.server.app.jobs.get(path.rsplit("/", 1)[1])
            return self.send(200, job.snapshot()) if job else self.send(404, {"error": "Calculation not found."})
        relative = "index.html" if path == "/" else path.lstrip("/")
        file = (STATIC / relative).resolve()
        mime = mimetypes.guess_type(relative)[0] or "application/octet-stream"
        if file.is_relative_to(STATIC.resolve()) and file.is_file():
            return self.send(200, file.read_bytes(), mime)
        # Packaged apps may keep files inside the archive rather than on disk.
        if ".." not in relative.split("/"):
            try:
                data = pkgutil.get_data("webapp", "static/" + relative)
                if data is not None:
                    return self.send(200, data, mime)
            except OSError:
                pass
        self.send(404, {"error": "Not found."})

    def do_POST(self):
        if (not self.local_request() or not secrets.compare_digest(self.headers.get("X-ChessLab-Token", ""), self.server.app.token)):
            return self.send(403, {"error": "Reload Chess Lab to reconnect."})
        if self.headers.get_content_type() != "application/json":
            return self.send(415, {"error": "Expected JSON."})
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 200000:
                return self.send(413, {"error": "This input is too large."})
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError("Expected a position object.")
            path = urlsplit(self.path).path
            if path == "/api/position":
                board, root = parse_position(data)
                return self.send(200, position_data(board, root))
            if path == "/api/pgn":
                text = data.get("pgn", "")
                if not isinstance(text, str) or len(text) > 180000:
                    raise ValueError("PGN is too large.")
                game = chess.pgn.read_game(io.StringIO(text))
                if game is None or game.errors:
                    raise ValueError("Could not read this PGN. Check its move notation.")
                board = game.end().board()
                if not board.is_valid():
                    raise ValueError(validity_message(board))
                return self.send(200, position_data(board, board.root().fen(en_passant="fen")))
            if path == "/api/eval":
                board, root = parse_position(data, require_valid=True)
                if board.is_game_over():
                    return self.send(200, {"fen": board.fen(en_passant="fen"), "over": True})
                return self.send(200, self.server.app.evaluator.evaluate(board, root))
            if path == "/api/analyze":
                return self.send(202, self.server.app.start(data))
            if path.startswith("/api/analysis/") and path.endswith("/stop"):
                job = self.server.app.jobs.get(path.split("/")[3])
                if job:
                    job.stopped.set()
                return self.send(200, {"stopped": bool(job)})
            if path == "/api/shutdown":
                self.send(200, {"closed": True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            self.send(404, {"error": "Not found."})
        except (ValueError, TypeError, KeyError) as exc:
            self.send(400, {"error": str(exc)})
        except Exception:
            logging.exception("Request failed")
            self.send(500, {"error": "This action could not be completed. Please try again."})


def serve_in_background(ports=(8766, 8767, 8768, 8769)):
    """Start Chess Lab inside another program (the Android app). Returns the port.
    A fixed port keeps the WebView's saved positions between launches."""
    app = Application()
    for port in ports:
        try:
            server = Server(("127.0.0.1", port), app)
            break
        except OSError:
            continue
    else:
        server = Server(("127.0.0.1", 0), app)
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .1}, daemon=True).start()
    return server.server_port


def main():
    parser = argparse.ArgumentParser(description="Chess Lab — local chess analysis")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true", default=getattr(sys, "frozen", False))
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if args.port:
        # Reopening the launcher keeps the same browser storage and engine process.
        url = f"http://127.0.0.1:{args.port}/"
        try:
            with build_opener(ProxyHandler({})).open(url + "api/config", timeout=.5) as response:
                existing = json.load(response)
            if existing.get("app") == "Chess Lab":
                if args.open and not args.no_browser:
                    webbrowser.open(url)
                if sys.stdout:
                    print("Chess Lab is already running:", url, flush=True)
                return
        except (OSError, ValueError):
            pass
    app = Application()
    try:
        server = Server(("127.0.0.1", args.port), app)
    except OSError:
        # Do not interfere with another local service: choose an available port.
        server = Server(("127.0.0.1", 0), app)
    url = f"http://127.0.0.1:{server.server_port}/"
    if sys.stdout:
        print("Chess Lab:", url, flush=True)
    if args.open and not args.no_browser:
        threading.Timer(.3, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever(poll_interval=.1)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        app.close()

