from dataclasses import dataclass


KEYS = {"wtime", "btime", "winc", "binc", "movestogo", "depth", "nodes", "mate", "movetime"}


def parse_go(command):
    words = command.split()[1:]
    params = {}
    roots = []
    i = 0
    while i < len(words):
        word = words[i]
        if word == "searchmoves":
            i += 1
            while i < len(words) and words[i] not in KEYS | {"infinite", "ponder"}:
                roots.append(words[i])
                i += 1
            continue
        if word in KEYS:
            if i + 1 >= len(words):
                raise ValueError(f"Missing go {word} value")
            params[word] = max(1 if word in {"depth", "nodes", "mate", "movestogo"} else 0, int(words[i + 1]))
            i += 2
        else:
            params[word] = True
            i += 1
    return params, roots


@dataclass
class Budget:
    seconds: float | None
    depth: int | None = None
    nodes: int | None = None


def budget(params, white, overhead=30):
    reserve = max(0, overhead) / 1000
    if "movetime" in params:
        seconds = max(0.001, params["movetime"] / 1000 - reserve)
    elif "wtime" in params or "btime" in params:
        remaining = params.get("wtime" if white else "btime", 0) / 1000
        increment = params.get("winc" if white else "binc", 0) / 1000
        moves = params.get("movestogo", 30)
        available = max(0.001, remaining - reserve)
        seconds = max(0.001, min(available * 0.20, available / (moves + 2) + increment * 0.75))
    else:
        seconds = None
    return Budget(seconds, params.get("depth"), params.get("nodes"))

