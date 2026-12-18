import os
from pathlib import Path
import sys

import psutil


def project_root():
    return Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]


def core_path():
    override = os.environ.get("STOCKFISH_EXECUTABLE")
    if override:
        path = Path(override).expanduser().resolve()
    else:
        root = project_root()
        exe = (".exe" if os.name == "nt" else "")
        path = root / (("core/stockfish" if getattr(sys, "frozen", False) else "vendor/stockfish") + exe)
    if not path.is_file():
        raise FileNotFoundError(f"Stockfish missing at {path}. Run Install.ps1 first.")
    return path


def defaults():
    logical = os.cpu_count() or 1
    memory_mb = psutil.virtual_memory().total // (1024 * 1024)
    # Dedicated-engine throughput uses SMT too. The GUI can reserve threads
    # for other work; the measured host scales best to all 12 logical CPUs.
    return {"Threads": min(logical, 64), "Hash": max(64, min(2048, int(memory_mb // 16))),
            "Move Overhead": 30}

