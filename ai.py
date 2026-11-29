"""Alpha-beta chess move selection for the local engine."""

from functools import lru_cache
from itertools import chain
from random import Random, choice
from time import monotonic

from engine import Board, Move


_MATERIAL = {"p": 100, "n": 320, "b": 330, "r": 500, "q": 900, "k": 0}
_MATE = 100_000
_MATE_THRESHOLD = _MATE - 1_000
_QUIESCENCE_DEPTH = 4
_TT_CAPACITY = 32_768
_REPETITION_PENALTY = 80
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
    checked = board.is_attacked(king, enemy)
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

    moves = board.pseudo_moves()
    if not probe_only:
        if captures_only:
            captures, quiet = [], []
            for move in moves:
                (captures if _victim(board, move) is not None else quiet).append(move)
            moves = chain(_ordered_moves(board, captures), quiet)
        else:
            killer = killers.get(ply) if depth > 0 else None
            moves = (_search_order(board, moves, killer, preferred) if preferred is not None
                     else _ordered_moves(board, moves, killer))

    has_legal_move = False
    for move in moves:
        victim = squares[move.to]
        en_passant = victim is None and move.to == board.ep and squares[move.frm] in "Pp"
        capture = victim is not None or en_passant
        search_move = not probe_only and (capture or not captures_only)
        must_check = checked or king_lines[move.frm] or en_passant
        if not search_move and not must_check:
            return draw_score if draw else best

        board.push(move, _record=search_move)
        try:
            if must_check and board.is_attacked(move.to if move.frm == king else king, enemy):
                continue
            has_legal_move = True
            if draw:
                return draw_score
            if not search_move:
                break  # Captures precede other moves at the horizon.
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


def choose_move(board: Board, depth: int = 3, time_limit: float | None = None) -> Move | None:
    """Return a legal book or search move, or None when the game is over.

    A time limit in seconds enables iterative deepening. If depth one cannot
    finish in time, return the first ordered legal move.
    """
    deadline = None if time_limit is None else monotonic() + time_limit
    moves = board.legal_moves()
    if not moves or _is_draw(board):
        return None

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

    mate = Board("7k/5Q2/6K1/8/8/8/8/8 w - - 0 1")
    mate.push(choose_move(mate))
    assert mate.is_checkmate()
    assert choose_move(mate) is None
    table = {}
    assert _search(mate, 1, 1, -_MATE, _MATE, {}, table=table) == 1 - _MATE
    assert _search(mate, 1, 3, -_MATE, _MATE, {}, table=table) == 3 - _MATE

    draw = Board("7k/8/6K1/8/8/8/8/8 b - - 0 1")
    assert choose_move(draw) is None
    assert _search(draw, 0, 1, -_MATE, _MATE, {}) == 0

    repeat = Board("6nk/8/8/8/8/8/Q7/6NK b - - 0 1")
    for uci in ("g8f6", "g1f3", "f6g8", "f3g1") * 2:
        repeat.push(Move.from_uci(uci))
    assert choose_move(repeat) is None
    assert _search(repeat, 0, 1, -_MATE, _MATE, {}) == 0
    assert _search(repeat, 0, 1, -_MATE, _MATE, {},
                   repetition_penalty=_REPETITION_PENALTY) == _REPETITION_PENALTY

    print("Self-test passed.")
