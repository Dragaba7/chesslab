"""Material investment is measured by replaying legal PVs, not by move labels."""
from dataclasses import dataclass, asdict
import math
import time
from collections import Counter

import chess

VALUES = {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330,
          chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}


@dataclass
class Investment:
    net: int = 0
    sustained: int = 0
    lost: int = 0
    gained: int = 0
    queen: bool = False
    pieces: int = 0
    checks: int = 0
    mate: bool = False
    plies: int = 0
    types: tuple[str, ...] = ()
    first_investment_ply: int = 0

    @property
    def meaningful(self):
        return self.net >= 70

    @property
    def beauty(self):
        if not self.meaningful:
            return 0.0
        # Large material, a queen, and multiple pieces receive explicit preference.
        value = (35 * math.log1p(self.net / 100) + (65 if self.queen else 0)
                + 32 * max(0, self.pieces - 1) + min(self.checks, 6) * 4
                + 12 * math.log1p(self.sustained / 100))
        return value / (1 + max(0, self.first_investment_ply - 5) * .15)

    def dictionary(self):
        return asdict(self)


def captured(board, move):
    return chess.Piece(chess.PAWN, not board.turn) if board.is_en_passant(move) else board.piece_at(move.to_square)


def trace(board, pv):
    b = board.copy(stack=False)
    side = b.turn
    lost = gained = checks = 0
    lost_types = []
    gained_types = []
    snapshots = []
    first_investment = 0
    for uci in pv[:40]:
        try:
            move = chess.Move.from_uci(uci) if isinstance(uci, str) else uci
        except ValueError:
            break
        if move not in b.legal_moves:
            break
        turn = b.turn
        victim = captured(b, move)
        if victim:
            if victim.color == side:
                lost += VALUES[victim.piece_type]
                lost_types.append(victim.piece_type)
            else:
                gained += VALUES[victim.piece_type]
                gained_types.append(victim.piece_type)
        if move.promotion:
            bonus = VALUES[move.promotion] - VALUES[chess.PAWN]
            if turn == side:
                gained += bonus
            else:
                lost += bonus
        if turn == side and b.gives_check(move):
            checks += 1
        b.push(move)
        # Record after OUR reply. An equal capture/recapture is settled here.
        if turn == side:
            unmatched = Counter(lost_types) - Counter(gained_types)
            snapshots.append((max(0, lost - gained), tuple(unmatched.elements())))
            if lost - gained >= 70 and not first_investment:
                first_investment = len(b.move_stack)
    mate = b.is_checkmate() and b.turn != side
    peak = 0
    types = ()
    sustained = 0
    for i, (debt, lost_here) in enumerate(snapshots):
        if debt > peak:
            peak, types = debt, lost_here
        if i + 1 < len(snapshots):
            sustained = max(sustained, min(debt, snapshots[i + 1][0]))
    return Investment(peak, sustained, lost, gained, chess.QUEEN in types,
                      sum(t != chess.PAWN for t in types), checks, mate,
                      len(b.move_stack), tuple(chess.piece_name(t) for t in types), first_investment)


def exchange_gain(board, target, depth=6, deadline=None, stop=None):
    """Optional-capture local SEE; legal moves handle pins, kings, EP, promotions."""
    if depth <= 0 or (deadline and time.monotonic() >= deadline) or (stop and stop.is_set()):
        return 0
    best = 0
    captures = [m for m in board.generate_legal_captures() if m.to_square == target]
    # Least valuable attacker is usually sufficient, but consider all to handle pins/x-rays.
    captures.sort(key=lambda m: VALUES[board.piece_type_at(m.from_square)])
    for move in captures:
        victim = captured(board, move)
        gain = VALUES[victim.piece_type] if victim else 0
        if move.promotion:
            gain += VALUES[move.promotion] - 100
        board.push(move)
        gain -= exchange_gain(board, target, depth - 1, deadline, stop)
        board.pop()
        best = max(best, gain)
    return best


def offer(board, move, deadline=None, stop=None):
    victim = captured(board, move)
    gain = VALUES[victim.piece_type] if victim else 0
    if move.promotion:
        gain += VALUES[move.promotion] - 100
    b = board.copy(stack=False)
    b.push(move)
    if not b.is_attacked_by(b.turn, move.to_square):
        return 0
    result = max(0, exchange_gain(b, move.to_square, deadline=deadline, stop=stop) - gain)
    return 0 if deadline and time.monotonic() >= deadline else result


def probes(board, excluded, limit=6, deadline=None, stop=None):
    if limit <= 0:
        return []
    ranked = []
    ignored = []
    side = board.turn
    # A combination can sacrifice a rook already under attack by ignoring the
    # threat with a forcing pawn/knight move. Looking only at the moved unit
    # would never discover such moves outside the leading MultiPV roots.
    loose = [square for square, piece in board.piece_map().items()
             if piece.color == side and VALUES[piece.piece_type] >= 320
             and board.is_attacked_by(not side, square)] if not board.is_check() else []
    for move in board.legal_moves:
        if (deadline and time.monotonic() >= deadline) or (stop and stop.is_set()):
            break
        if move.uci() in excluded:
            continue
        investment = offer(board, move, deadline, stop)
        piece = board.piece_type_at(move.from_square)
        forcing = (1200 if board.gives_check(move) else 0) + (200 if board.is_capture(move) else 0)
        if investment >= 70:
            ranked.append((forcing + investment + (400 if piece == chess.QUEEN else 0), move.uci()))
        if loose:
            b = board.copy(stack=False)
            victim = captured(b, move)
            immediate_gain = VALUES[victim.piece_type] if victim else 0
            b.push(move)
            for square in loose:
                if square == move.from_square or (deadline and time.monotonic() >= deadline):
                    continue
                if not b.piece_at(square) or b.color_at(square) != side:
                    continue
                debt = exchange_gain(b, square, deadline=deadline, stop=stop) - immediate_gain
                if debt >= 70 and not (deadline and time.monotonic() >= deadline):
                    rank = chess.square_rank(move.to_square) if side else 7 - chess.square_rank(move.to_square)
                    king = b.king(not side)
                    king_file = 70 if king is not None and chess.square_file(king) == chess.square_file(move.to_square) else 0
                    central = int((3.5 - abs(chess.square_file(move.to_square) - 3.5)) * 15)
                    initiative = (180 + rank * 12 + king_file + central) if piece == chess.PAWN else king_file
                    ignored.append((debt + forcing + initiative, move.uci()))
                    break
    # Reserve discovery slots for combinations that ignore an existing threat.
    result = []
    for _, move in sorted(ignored, reverse=True)[:max(1, limit // 2)]:
        if move not in result:
            result.append(move)
    for _, move in sorted(ranked, reverse=True) + sorted(ignored, reverse=True):
        if move not in result:
            result.append(move)
        if len(result) >= limit:
            break
    return result[:limit]

