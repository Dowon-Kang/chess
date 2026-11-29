"""Alpha-beta chess move selection for the local engine."""

from functools import lru_cache
from math import exp
from random import Random, choice, choices
from time import monotonic

from engine import BISHOP_D, KING, KNIGHT, ROOK_D, Board, Move


_MATERIAL = {"p": 100, "n": 320, "b": 330, "r": 500, "q": 900, "k": 0}
_MATE = 100_000
_MATE_THRESHOLD = _MATE - 1_000
_QUIESCENCE_DEPTH = 4
_TT_CAPACITY = 32_768
_REPETITION_PENALTY = 80
_LOSS_LABELS = ((10, "best"), (50, "good"), (100, "inaccuracy"), (250, "mistake"))
# Maximum depth, candidate count, and tolerance for centipawn loss for levels 1–9.
_SKILL_SETTINGS = (
    (0, 12, 500), (0, 10, 260), (1, 10, 220), (1, 8, 120), (2, 7, 55),
    (2, 6, 36), (3, 5, 28), (4, 4, 12), (5, 3, 6),
)
_EXACT, _LOWER, _UPPER = range(3)
_CENTER = (-3, -2, -1, 0, 0, -1, -2, -3)
_PAWN_ADVANCE = (0, 0, 3, 8, 15, 24, 34, 0)
_PASSED_BONUS = (0, 0, 5, 15, 33, 66, 120, 0)
_CENTER_PAWN = (0, 0, 6, 23, 29, 14, 0, 0)
_PHASE = {"p": 0, "n": 1, "b": 1, "r": 2, "q": 4, "k": 0}
_MAX_PHASE = 24
_FILES = tuple(0x0101010101010101 << file for file in range(8))
_ADJACENT_FILES = tuple(
    sum(_FILES[neighbor] for neighbor in (file - 1, file + 1) if 0 <= neighbor < 8)
    for file in range(8)
)
_FORWARD_RANKS = (
    tuple((1 << (8 * rank)) - 1 for rank in range(8)),
    tuple(((1 << 64) - 1) ^ ((1 << (8 * (rank + 1))) - 1) for rank in range(8)),
)
_KING_ENDGAME = tuple(14 * (_CENTER[square // 8] + _CENTER[square % 8]) for square in range(64))
_KING_LINES = tuple(
    tuple(r == kr or f == kf or abs(r - kr) == abs(f - kf)
          for r in range(8) for f in range(8))
    for kr in range(8) for kf in range(8)
)
_OPENING_LINES = (
    "e2e4 e7e5 g1f3 b8c6 f1b5 a7a6",
    "e2e4 e7e5 g1f3 b8c6 f1c4 g8f6",
    "e2e4 e7e5 g1f3 g8f6 f3e5 d7d6",
    "e2e4 c7c5 g1f3 d7d6 d2d4 c5d4",
    "e2e4 c7c5 g1f3 b8c6 d2d4 c5d4",
    "e2e4 e7e6 d2d4 d7d5 b1c3 g8f6",
    "e2e4 c7c6 d2d4 d7d5 b1c3 d5e4",
    "d2d4 d7d5 c2c4 e7e6 b1c3 g8f6",
    "d2d4 d7d5 c2c4 c7c6 g1f3 g8f6",
    "d2d4 g8f6 c2c4 g7g6 b1c3 f8g7",
    "d2d4 g8f6 c2c4 e7e6 b1c3 f8b4",
    "c2c4 e7e5 b1c3 g8f6 g2g3 d7d5",
    "g1f3 d7d5 g2g3 g8f6 f1g2 e7e6",
)


class _SearchTimeout(Exception):
    pass


def _rays(directions, limit):
    geometry = []
    for square in range(64):
        rank, file = divmod(square, 8)
        rays = []
        for df, dr in directions:
            ray = []
            for step in range(1, limit + 1):
                f, r = file + df * step, rank + dr * step
                if not (0 <= f < 8 and 0 <= r < 8):
                    break
                ray.append(r * 8 + f)
            if ray:
                rays.append(tuple(ray))
        geometry.append(tuple(rays))
    return tuple(geometry)


def _jumps(directions):
    return tuple(tuple(ray[0] for ray in rays) for rays in _rays(directions, 1))


_ROOK_RAYS = _rays(ROOK_D, 7)
_BISHOP_RAYS = _rays(BISHOP_D, 7)
_QUEEN_RAYS = tuple(rook + bishop for rook, bishop in zip(_ROOK_RAYS, _BISHOP_RAYS))
_KNIGHT_JUMPS, _KING_JUMPS = _jumps(KNIGHT), _jumps(KING)
_PAWN_JUMPS = (_jumps(((-1, -1), (1, -1))), _jumps(((-1, 1), (1, 1))))
_SLIDER_RAYS = {"r": _ROOK_RAYS, "b": _BISHOP_RAYS, "q": _QUEEN_RAYS}
_ENEMY_PIECES = (frozenset("PNBRQK"), frozenset("pnbrqk"))
_ATTACKERS = (("p", "n", "k", "rq", "bq"), ("P", "N", "K", "RQ", "BQ"))


def _is_attacked(squares, square, by_white):
    pawn, knight, king, straight, diagonal = _ATTACKERS[by_white]
    # A pawn's source lies one step in the direction opposite to its attack.
    for source in _PAWN_JUMPS[not by_white][square]:
        if squares[source] == pawn:
            return True
    for source in _KNIGHT_JUMPS[square]:
        if squares[source] == knight:
            return True
    for source in _KING_JUMPS[square]:
        if squares[source] == king:
            return True
    for ray in _ROOK_RAYS[square]:
        for source in ray:
            piece = squares[source]
            if piece is not None:
                if piece in straight:
                    return True
                break
    for ray in _BISHOP_RAYS[square]:
        for source in ray:
            piece = squares[source]
            if piece is not None:
                if piece in diagonal:
                    return True
                break
    return False


def _capture_moves(squares, white, ep):
    """Generate pseudo-legal captures without creating any quiet Move objects."""
    moves = []
    enemies = _ENEMY_PIECES[white]
    pawn_jumps = _PAWN_JUMPS[white]
    last_rank = 7 if white else 0
    for source, piece in enumerate(squares):
        if piece is None or piece in enemies:
            continue
        kind = piece.lower()
        if kind == "p":
            for target in pawn_jumps[source]:
                if squares[target] in enemies or target == ep:
                    Board._add_pawn(moves, source, target, last_rank)
        elif kind in "nk":
            jumps = _KNIGHT_JUMPS if kind == "n" else _KING_JUMPS
            for target in jumps[source]:
                if squares[target] in enemies:
                    moves.append(Move(source, target))
        else:
            for ray in _SLIDER_RAYS[kind][source]:
                for target in ray:
                    victim = squares[target]
                    if victim is not None:
                        if victim in enemies:
                            moves.append(Move(source, target))
                        break
    return moves


@lru_cache(maxsize=1)
def _opening_book():
    book = {}
    for line in _OPENING_LINES:
        board = Board()
        for uci in line.split():
            move = Move.from_uci(uci)
            moves = book.setdefault(board.positions[-1], [])
            if move not in moves:
                moves.append(move)
            board.push(move)
    return book


def _square_bonuses(piece, rank, file):
    center = _CENTER[rank] + _CENTER[file]
    return {
        "p": _PAWN_ADVANCE[rank] + _CENTER_PAWN[rank] * (3 + _CENTER[file]) // 3,
        "n": 14 * center + 8 * (rank >= 2),
        "b": 6 * center + 10 * (rank >= 1),
        "r": 24 * (rank == 6) + 2 * _CENTER[file],
        "q": 3 * center - 8 * (rank >= 3),
        "k": -13 * rank + (26 if file in (1, 2, 6) else 0),
    }[piece]


# Tables are indexed from White's side. Black's ranks are mirrored.
_PIECE_SQUARE = {
    piece: tuple(_square_bonuses(piece, rank, file)
                 for rank in range(8) for file in range(8))
    for piece in _MATERIAL
}
_EVAL_PIECES = {
    piece: (
        tuple(sign * (_MATERIAL[kind] + _PIECE_SQUARE[kind][square ^ mirror])
              for square in range(64)),
        _PHASE[kind],
        sign * _MATERIAL[kind],
    )
    for kind in _MATERIAL if kind != "k"
    for piece, sign, mirror in ((kind.upper(), 1, 0), (kind, -1, 56))
}


@lru_cache(maxsize=8_192)
def _pawn_structure(pawns, enemies, white):
    score = 0
    remaining = pawns
    while remaining:
        bit = remaining & -remaining
        remaining ^= bit
        rank, file = divmod(bit.bit_length() - 1, 8)
        forward = _FORWARD_RANKS[white][rank]
        same_file = _FILES[file]
        adjacent = _ADJACENT_FILES[file]
        if pawns & same_file & forward:
            score -= 17  # Penalize each pawn behind the foremost pawn on its file.
        elif not enemies & (same_file | adjacent) & forward:
            score += _PASSED_BONUS[rank if white else 7 - rank]
        if not pawns & adjacent:
            score -= 16
        else:
            rank_mask = 0xff << (8 * rank)
            support_rank = rank_mask >> 8 if white else rank_mask << 8
            if pawns & adjacent & (rank_mask | support_rank):
                score += 8
    return score


@lru_cache(maxsize=8_192)
def _rook_files(rooks, pawns, enemies):
    score = 0
    while rooks:
        bit = rooks & -rooks
        rooks ^= bit
        file = _FILES[(bit.bit_length() - 1) % 8]
        if not pawns & file:
            score += 12 if enemies & file else 24
    return score


@lru_cache(maxsize=8_192)
def _king_score(square, pawns, white, phase):
    relative_square = square if white else square ^ 56
    file = square % 8
    nearby_files = _FILES[file] | _ADJACENT_FILES[file]
    front_rank = square // 8 + (1 if white else -1)
    front = 0xff << (8 * front_rank) if 0 <= front_rank < 8 else 0
    shelter = (pawns & nearby_files & front).bit_count()
    open_files = sum(not pawns & _FILES[f] for f in range(max(0, file - 1), min(8, file + 2)))
    opening = _PIECE_SQUARE["k"][relative_square] + 14 * shelter - 15 * open_files
    ending = _KING_ENDGAME[square]
    return (phase * opening + (_MAX_PHASE - phase) * ending) // _MAX_PHASE


def _evaluate(board):
    score = _evaluate_squares(board.positions[-1][0])
    return score if board.turn == "w" else -score


@lru_cache(maxsize=16_384)
def _evaluate_squares(squares):
    """Return the static score from White's perspective."""
    score = 0
    phase = 0
    white_pawns = black_pawns = 0
    white_bishops = black_bishops = 0
    white_rooks = black_rooks = 0
    material = 0
    for square, piece in enumerate(squares):
        if piece is None:
            continue
        if piece == "K":
            white_king = square
            continue
        if piece == "k":
            black_king = square
            continue
        values, weight, signed_material = _EVAL_PIECES[piece]
        score += values[square]
        phase += weight
        material += signed_material
        if piece == "P":
            white_pawns |= 1 << square
        elif piece == "p":
            black_pawns |= 1 << square
        elif piece == "B":
            white_bishops |= 1 << ((square // 8 + square % 8) % 2)
        elif piece == "b":
            black_bishops |= 1 << ((square // 8 + square % 8) % 2)
        elif piece == "R":
            white_rooks |= 1 << square
        elif piece == "r":
            black_rooks |= 1 << square
    score += _pawn_structure(white_pawns, black_pawns, True)
    score -= _pawn_structure(black_pawns, white_pawns, False)
    score += 40 * ((white_bishops == 3) - (black_bishops == 3))
    score += _rook_files(white_rooks, white_pawns, black_pawns)
    score -= _rook_files(black_rooks, black_pawns, white_pawns)
    phase = min(phase, _MAX_PHASE)
    score += _king_score(white_king, white_pawns, True, phase)
    score -= _king_score(black_king, black_pawns, False, phase)
    if phase <= 6 and abs(material) >= 300:
        better, worse = (white_king, black_king) if material > 0 else (black_king, white_king)
        distance = max(abs(better % 8 - worse % 8), abs(better // 8 - worse // 8))
        conversion = -_KING_ENDGAME[worse] + 12 * (7 - distance)
        score += conversion if material > 0 else -conversion
    return score


def _victim(board, move):
    victim = board.squares[move.to]
    if victim is None and move.to == board.ep and board.squares[move.frm] in "Pp":
        return "p"
    return victim


def _zobrist_keys():
    rng = Random(0xC4E55)
    pieces = {piece: tuple(rng.getrandbits(64) for _ in range(64)) for piece in "PNBRQKpnbrqk"}
    castling = {right: rng.getrandbits(64) for right in "KQkq"}
    ep = tuple(rng.getrandbits(64) for _ in range(64))
    return pieces, castling, ep, rng.getrandbits(64)


_Z_PIECES, _Z_CASTLING, _Z_EP, _Z_BLACK = _zobrist_keys()


@lru_cache(maxsize=16_384)
def _zobrist(position):
    squares, turn, castling, ep = position
    key = _Z_BLACK if turn == "b" else 0
    for square, piece in enumerate(squares):
        if piece is not None:
            key ^= _Z_PIECES[piece][square]
    for right in castling:
        key ^= _Z_CASTLING[right]
    if ep is not None:
        key ^= _Z_EP[ep]
    return key


def _shift_mate_score(score, plies):
    if score >= _MATE_THRESHOLD:
        return score + plies
    if score <= -_MATE_THRESHOLD:
        return score - plies
    return score


def _ordered_moves(board, moves, killer=None):
    def priority(move):
        victim = _victim(board, move)
        if victim is None and move.promo is None:
            return (1,) if killer is not None and move == killer else (0,)
        promotion = _MATERIAL[move.promo] - _MATERIAL["p"] if move.promo else 0
        if victim is None:
            return (2, promotion)
        attacker = board.squares[move.frm].lower()
        # A king capture comes last among attackers of the same victim.
        attacker_value = 1_000 if attacker == "k" else _MATERIAL[attacker]
        return (3, _MATERIAL[victim.lower()], -attacker_value, promotion)

    return sorted(moves, key=priority, reverse=True)


def _search_order(board, moves, killer, preferred):
    """Try the table move before doing any sorting at a likely cutoff node."""
    try:
        moves.remove(preferred)
    except ValueError:
        pass
    else:
        yield preferred
    yield from _ordered_moves(board, moves, killer)


def _is_draw(board):
    return board.halfmove >= 100 or board.is_threefold() or board.is_insufficient_material()


def _has_safe_pawn_push(squares, king_lines, white):
    """Prove a legal move for a stand-pat cutoff without generating every move."""
    pawn, step = ("P", 8) if white else ("p", -8)
    start = 8
    while True:
        try:
            square = squares.index(pawn, start, 56)
        except ValueError:
            return False
        # Away from the king's lines, vacating the source cannot reveal a check.
        if not king_lines[square] and squares[square + step] is None:
            return True
        start = square + 1


def _search(board, depth, ply, alpha, beta, killers, deadline=None, table=None, history_key=0,
            repetition_penalty=0):
    """Search captures at the horizon and allow all legal replies to check."""
    if deadline is not None and monotonic() >= deadline:
        raise _SearchTimeout

    key = entry = preferred = None
    # Keep hashing out of the capture search, where positions rarely recur.
    if table is not None and depth > 0:
        if board.halfmove == 0:
            history_key = 0
        # Repetition depends on the counts of earlier reversible positions.
        # Summing their hashes retains multiplicity independently of move order.
        position_key = _zobrist(board.positions[-1])
        key = (position_key, board.halfmove, history_key)
        history_key += position_key
        entry = table.get(key)
        if entry is not None:
            stored_depth, stored_score, bound, preferred = entry
            if stored_depth == depth:
                score = _shift_mate_score(stored_score, -ply)
                if (bound == _EXACT or (bound == _LOWER and score >= beta)
                        or (bound == _UPPER and score <= alpha)):
                    return score
        else:
            # Move hints are safe across histories. Scores still use the full key.
            preferred = table.get(position_key)

    original_alpha = alpha
    white = board.turn == "w"
    enemy = not white
    squares = board.squares
    king = board.king_sq(white)
    king_lines = _KING_LINES[king]
    checked = _is_attacked(squares, king, enemy)
    # Two returns to the same position need at least eight reversible plies.
    repeated = board.halfmove >= 8 and board.is_threefold()
    draw = repeated or board.halfmove >= 100 or (squares.count(None) >= 61 and board.is_insufficient_material())
    captures_only = depth <= 0 and not checked
    best = -_MATE
    best_move = None
    if captures_only and not draw:
        best = _evaluate(board)
        alpha = max(alpha, best)

    # Even a stand-pat cutoff needs one legal move to rule out stalemate.
    probe_only = draw or (captures_only and (alpha >= beta or depth <= -_QUIESCENCE_DEPTH))
    draw_score = (repetition_penalty if ply % 2 else -repetition_penalty) if repeated else 0
    if probe_only and not checked:
        if draw and draw_score == 0:
            return 0  # Stalemate and the other draws have the same score.
        if _has_safe_pawn_push(squares, king_lines, white):
            return draw_score if draw else best

    tactical_moves = captures_only and not probe_only
    if tactical_moves:
        moves = _capture_moves(squares, white, board.ep)
        if len(moves) > 1:
            moves = _ordered_moves(board, moves)
    else:
        moves = board.pseudo_moves()
        if not probe_only:
            killer = killers.get(ply) if depth > 0 else None
            moves = (_search_order(board, moves, killer, preferred) if preferred is not None
                     else _ordered_moves(board, moves, killer))

    has_legal_move = False
    for move in moves:
        victim = squares[move.to]
        en_passant = victim is None and move.to == board.ep and squares[move.frm] in "Pp"
        capture = victim is not None or en_passant
        search_move = not probe_only
        must_check = checked or king_lines[move.frm] or en_passant
        if not search_move and not must_check:
            return draw_score if draw else best

        board.push(move, _record=search_move)
        try:
            if must_check and _is_attacked(squares, move.to if move.frm == king else king, enemy):
                continue
            has_legal_move = True
            if draw:
                return draw_score
            if not search_move:
                break
            score = -_search(board, depth - 1, ply + 1, -beta, -alpha, killers,
                             deadline, table, history_key, repetition_penalty)
        finally:
            board.pop(_record=search_move)

        if score > best:
            best, best_move = score, move
        alpha = max(alpha, score)
        if alpha >= beta:
            if depth > 0 and not capture and move.promo is None:
                killers[ply] = move
            break
    if not has_legal_move:
        # A quiet move still rules out stalemate when there were no legal captures.
        if tactical_moves and (_has_safe_pawn_push(squares, king_lines, white) or board.legal_moves()):
            return best
        # Prefer delivering mate sooner and delaying an unavoidable loss.
        best = ply - _MATE if checked else 0
    if key is not None:
        bound = _LOWER if best >= beta else _UPPER if best <= original_alpha else _EXACT
        if entry is None:
            can_store = len(table) < _TT_CAPACITY
        else:
            can_store = depth > entry[0] or (depth == entry[0] and (bound == _EXACT or entry[2] != _EXACT))
        if can_store:
            table[key] = (depth, _shift_mate_score(best, ply), bound, best_move)
            if best_move is not None and len(table) < _TT_CAPACITY:
                table[position_key] = best_move
    return best


def _search_root(board, moves, depth, table, history_key, repetition_penalty, deadline=None):
    killers = {}
    best_move = moves[0]
    best_score = -_MATE

    allow_reduction = depth >= 2 and not board.in_check()
    for index, move in enumerate(moves):
        reduce = (allow_reduction and index >= 8 and abs(best_score) < _MATE_THRESHOLD
                  and move.promo is None and _victim(board, move) is None)
        board.push(move)
        try:
            if reduce:
                # A late quiet move that beats the incumbent needs a full-depth search.
                score = -_search(board, depth - 2, 1, -best_score - 1, -best_score, killers,
                                 deadline, table, history_key, repetition_penalty)
                if score <= best_score:
                    continue
            score = -_search(board, depth - 1, 1, -_MATE, -best_score, killers,
                             deadline, table, history_key, repetition_penalty)
        finally:
            board.pop()

        if score > best_score:
            best_move, best_score = move, score
    return best_move


def _mate_in_one(board, moves):
    for move in moves:
        board.push(move, _record=False)
        try:
            if board.is_checkmate():
                return move
        finally:
            board.pop(_record=False)
    return None


def _skill_move(board, moves, depth, deadline, skill):
    depth_cap, candidate_count, tolerance = _SKILL_SETTINGS[skill - 1]
    max_depth = min(max(1, depth), depth_cap)
    candidates = []
    for move in moves:
        board.push(move)
        try:
            candidates.append((move, -_evaluate(board)))
        finally:
            board.pop()

    if max_depth:
        table = {}
        history_key = sum(_zobrist(position) for position in board.positions[-board.halfmove - 1:])
        repetition_penalty = _REPETITION_PENALTY if _evaluate(board) >= _REPETITION_PENALTY else 0
        depths = (max_depth,) if deadline is None else range(1, max_depth + 1)
        ordered = _ordered_moves(board, moves)
        for iteration in depths:
            scores = []
            best_score = -_MATE
            killers = {}
            try:
                for move in ordered:
                    # Moves outside the sampling band need only an upper bound.
                    floor = max(-_MATE, best_score - 4 * tolerance)
                    board.push(move)
                    try:
                        score = -_search(board, iteration - 1, 1, -_MATE, -floor, killers,
                                         deadline, table, history_key, repetition_penalty)
                    finally:
                        board.pop()
                    if score > floor:
                        scores.append((move, score))
                        best_score = max(best_score, score)
            except _SearchTimeout:
                break
            candidates = scores
            best = max(scores, key=lambda candidate: candidate[1])[0]
            ordered.remove(best)
            ordered.insert(0, best)

    candidates.sort(key=lambda candidate: candidate[1], reverse=True)
    best_score = candidates[0][1]
    pool = [(move, exp((score - best_score) / tolerance))
            for move, score in candidates[:candidate_count] if best_score - score <= 4 * tolerance]
    moves, weights = zip(*pool)
    return choices(moves, weights=weights, k=1)[0]


def choose_move(board: Board, depth: int = 3, time_limit: float | None = None,
                skill: int | None = None) -> Move | None:
    """Return a legal book or search move, or None when the game is over.

    A time limit in seconds enables iterative deepening. The strongest search
    falls back to the first ordered legal move if depth one cannot finish.
    Skill levels 1–9 limit search and sample candidate moves. Level 10 uses
    the strongest search. Explicit levels 4–10 always take mate in one.
    """
    if skill is not None and (type(skill) is not int or not 1 <= skill <= 10):
        raise ValueError("skill must be an integer from 1 to 10 or None")
    deadline = None if time_limit is None else monotonic() + time_limit
    moves = board.legal_moves()
    if not moves or _is_draw(board):
        return None

    if skill is not None:
        if skill >= 4:
            mate = _mate_in_one(board, moves)
            if mate is not None:
                return mate
        if skill < 10:
            return _skill_move(board, moves, depth, deadline, skill)

    if board.fullmove <= 3:
        book_moves = _opening_book().get(board.positions[-1], ())
        if book_moves:
            legal_book_moves = [move for move in moves if move in book_moves]
            if legal_book_moves:
                return choice(legal_book_moves)

    moves = _ordered_moves(board, moves)
    depth = max(1, depth)
    table = {}
    history_key = sum(_zobrist(position) for position in board.positions[-board.halfmove - 1:])
    repetition_penalty = _REPETITION_PENALTY if _evaluate(board) >= _REPETITION_PENALTY else 0
    if deadline is None:
        return _search_root(board, moves, depth, table, history_key, repetition_penalty)

    best_move = moves[0]
    for iteration in range(1, depth + 1):
        if monotonic() >= deadline:
            break
        try:
            move = _search_root(board, moves, iteration, table, history_key, repetition_penalty, deadline)
        except _SearchTimeout:
            break
        best_move = move
        # Search the previous iteration's principal move first at the root.
        moves.remove(best_move)
        moves.insert(0, best_move)
    return best_move


def evaluate_position(board: Board) -> int:
    """Return a one-ply search score in centipawns, positive for White."""
    score = _search(board, 1, 0, -_MATE, _MATE, {})
    return score if board.turn == "w" else -score


def _static_move_analysis(board, moves, played):
    """Compare legal successors when even the first search cannot finish."""
    best, best_score = played, -_MATE
    for move in moves:
        board.push(move)
        try:
            score = -_evaluate(board)
        finally:
            board.pop()
        if move == played:
            played_score = score
        if score > best_score:
            best, best_score = move, score
    return best, best_score, played_score, None


def _analysis_pv(board, first, depth, table, history_key):
    """Follow exact table entries from a completed analysis iteration."""
    line = [first]
    pushed = 0
    try:
        while len(line) < min(depth, 4):
            history_key += _zobrist(board.positions[-1])
            board.push(line[-1])
            pushed += 1
            if not board.halfmove:
                history_key = 0
            key = (_zobrist(board.positions[-1]), board.halfmove, history_key)
            entry = table.get(key)
            if (entry is None or entry[0] != depth - len(line) or entry[2] != _EXACT or entry[3] is None
                    or entry[3] not in board.legal_moves()):
                break
            line.append(entry[3])
    finally:
        for _ in range(pushed):
            board.pop()
    return line


def _pv_san(board, line):
    replay = Board(board.fen())
    san = []
    for move in line:
        san.append(replay.san(move))
        replay.push(move)
    return san


def _gain_reasons(board, line, score):
    """Explain the played move and the projected material change in its line."""
    replay = Board(board.fen())
    white = board.turn == "w"
    move = line[0]
    piece = board.squares[move.frm].lower()
    source = move.frm if white else move.frm ^ 56
    develops = (piece == "n" and source in (1, 6)) or (piece == "b" and source in (2, 5))
    castles = piece == "k" and abs(move.to - move.frm) == 2
    center = (27, 28, 35, 36)
    gain = 0
    for ply, reply in enumerate(line):
        victim = _victim(replay, reply)
        material = _MATERIAL[victim.lower()] if victim is not None else 0
        if reply.promo:
            material += _MATERIAL[reply.promo] - _MATERIAL["p"]
        gain += material if ply % 2 == 0 else -material
        replay.push(reply)
        if ply == 0:
            check = replay.in_check()
            controls_center = move.to in center or any(
                _is_attacked(replay.squares, square, white) and not _is_attacked(board.squares, square, white)
                for square in center
            )

    # A truncated line can stop before an obvious recapture.
    target = line[-1].to
    if gain > 0 and replay.turn != board.turn and _is_attacked(replay.squares, target, not white):
        gain -= _MATERIAL[replay.squares[target].lower()]
    tags = (
        (gain > 0, "wins_material"),
        (_MATE_THRESHOLD <= score < _MATE - 1, "threatens_mate"),
        (check, "delivers_check"),
        (develops, "develops"),
        (castles, "castles"),
        (controls_center, "controls_center"),
    )
    return [name for applies, name in tags if applies]


def analyze_move(board: Board, move: Move, time_limit: float = 0.3) -> dict:
    """Compare a legal move to the best move at the same completed search depth."""
    deadline = monotonic() + time_limit
    moves = board.legal_moves()
    if move not in moves or _is_draw(board):
        raise ValueError("analyze_move requires a legal move in an ongoing game")

    table = {}
    position_key = _zobrist(board.positions[-1])
    history_key = sum(_zobrist(position) for position in board.positions[-board.halfmove - 1:-1])
    root_key = (position_key, board.halfmove, history_key)
    child_history = history_key + position_key
    analysis = None
    for depth in range(1, 13):
        if monotonic() >= deadline:
            break
        killers = {}
        try:
            # A full window at the root stores both the exact score and its move.
            best_score = _search(board, depth, 0, -_MATE, _MATE, killers, deadline, table, history_key)
            best = table[root_key][3]
            played_score = best_score
            reply_victim = None
            if best != move:
                board.push(move)
                try:
                    played_score = -_search(board, depth - 1, 1, -_MATE, _MATE, killers,
                                            deadline, table, child_history)
                    if depth > 1:
                        child_key = (_zobrist(board.positions[-1]), board.halfmove,
                                     child_history if board.halfmove else 0)
                        reply = table.get(child_key)
                        if reply and reply[0] == depth - 1 and reply[2] == _EXACT and reply[3] is not None:
                            reply_victim = _victim(board, reply[3])
                finally:
                    board.pop()
        except _SearchTimeout:
            break
        analysis = best, best_score, played_score, reply_victim
        pv = _analysis_pv(board, best, depth, table, history_key)
        if best == move:
            played_pv = pv
        elif best_score - played_score <= 50:
            played_pv = _analysis_pv(board, move, depth, table, history_key)
        if len(moves) == 1 or (abs(best_score) >= _MATE_THRESHOLD and abs(played_score) >= _MATE_THRESHOLD):
            break

    if analysis is None:
        analysis = _static_move_analysis(board, moves, move)
        pv, played_pv = [analysis[0]], [move]
    best, best_score, played_score, reply_victim = analysis
    loss = max(0, best_score - played_score)
    label = next((name for limit, name in _LOSS_LABELS if loss <= limit), "blunder")
    reasons = []
    if loss > 100 and reply_victim is not None and _MATERIAL[reply_victim.lower()] >= 300:
        reasons.append("hangs_piece")
    if best_score >= _MATE_THRESHOLD > played_score:
        reasons.append("misses_mate")
    if played_score <= -_MATE_THRESHOLD < best_score:
        reasons.append("allows_mate")
    if loss > 50 and best != move and _victim(board, best) is not None:
        reasons.append("misses_capture")

    sign = 1 if board.turn == "w" else -1
    pv_san = _pv_san(board, pv)
    return {
        "best": str(best),
        "best_san": pv_san[0],
        "eval_before": sign * best_score,
        "eval_after": sign * played_score,
        "loss": loss,
        "label": label,
        "reasons": reasons,
        "pv": [str(move) for move in pv],
        "pv_san": pv_san,
        "gain_reasons": _gain_reasons(board, played_pv, played_score) if label in ("best", "good") else [],
    }


if __name__ == "__main__":
    for line in _OPENING_LINES:
        opening = Board()
        for uci in line.split():
            move = Move.from_uci(uci)
            assert move in opening.legal_moves(), (line, uci)
            opening.push(move)

    board = Board()
    squares = board.squares[:]
    positions = board.positions[:]
    assert choose_move(board) in board.legal_moves()
    assert board.squares == squares and board.positions == positions
    assert board.turn == "w" and not board.history
    assert (board.castling, board.ep, board.halfmove, board.fullmove) == (
        "KQkq", None, 0, 1
    )

    for level in range(1, 11):
        assert choose_move(board, time_limit=0, skill=level) in board.legal_moves()
        assert board.squares == squares and board.positions == positions and not board.history

    mate = Board("7k/5Q2/6K1/8/8/8/8/8 w - - 0 1")
    mate.push(choose_move(mate))
    assert mate.is_checkmate()
    assert choose_move(mate) is None
    assert evaluate_position(mate) == _MATE
    table = {}
    assert _search(mate, 1, 1, -_MATE, _MATE, {}, table=table) == 1 - _MATE
    assert _search(mate, 1, 3, -_MATE, _MATE, {}, table=table) == 3 - _MATE

    mate_in_one = Board("7k/5Q2/6K1/8/8/8/8/8 w - - 0 1")
    for level in range(4, 11):
        move = choose_move(mate_in_one, time_limit=0, skill=level)
        assert not mate_in_one.history and mate_in_one.turn == "w"
        mate_in_one.push(move)
        assert mate_in_one.is_checkmate()
        mate_in_one.pop()

    draw = Board("7k/8/6K1/8/8/8/8/8 b - - 0 1")
    assert choose_move(draw) is None
    assert evaluate_position(draw) == 0
    assert _search(draw, 0, 1, -_MATE, _MATE, {}) == 0

    repeat = Board("6nk/8/8/8/8/8/Q7/6NK b - - 0 1")
    for uci in ("g8f6", "g1f3", "f6g8", "f3g1") * 2:
        repeat.push(Move.from_uci(uci))
    assert choose_move(repeat) is None
    assert _search(repeat, 0, 1, -_MATE, _MATE, {}) == 0
    assert _search(repeat, 0, 1, -_MATE, _MATE, {},
                   repetition_penalty=_REPETITION_PENALTY) == _REPETITION_PENALTY

    fools_mate = Board()
    for uci in ("f2f3", "e7e5"):
        fools_mate.push(Move.from_uci(uci))
    blunders = (
        (Board("7k/8/8/8/7r/8/3Q4/K7 w - - 0 1"), "d2f4", "hangs_piece"),
        (Board("7k/8/8/8/4Q2r/8/8/K7 b - - 0 1"), "h8g8", "misses_capture"),
        (Board("7k/4Q3/6K1/8/8/8/8/8 w - - 0 1"), "e7f7", "misses_mate"),
        (fools_mate, "g2g4", "allows_mate"),
    )
    for position, uci, reason in blunders:
        snapshot = position.fen(), position.history[:], position.positions[:]
        report = analyze_move(position, Move.from_uci(uci))
        assert report["label"] == "blunder" and reason in report["reasons"], report
        assert report["best_san"] == position.san(Move.from_uci(report["best"]))
        assert report["pv"][0] == report["best"] and report["pv_san"][0] == report["best_san"]
        assert 1 <= len(report["pv"]) == len(report["pv_san"]) <= 4 and not report["gain_reasons"]
        sign = 1 if position.turn == "w" else -1
        assert report["loss"] == sign * (report["eval_before"] - report["eval_after"]) > 250
        assert (position.fen(), position.history, position.positions) == snapshot

    mating_move = analyze_move(blunders[2][0], Move.from_uci("e7g7"))
    assert mating_move["loss"] == 0 and mating_move["label"] == "best" and not mating_move["reasons"]
    assert mating_move["pv_san"] == ["Qg7#"] and "delivers_check" in mating_move["gain_reasons"]

    print("Self-test passed.")
