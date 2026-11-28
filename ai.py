"""Alpha-beta chess move selection for the local engine."""

from time import monotonic

from engine import Board, Move


_MATERIAL = {"p": 100, "n": 320, "b": 330, "r": 500, "q": 900, "k": 0}
_MATE = 100_000
_QUIESCENCE_DEPTH = 4
_CENTER = (-3, -2, -1, 0, 0, -1, -2, -3)
_PAWN_ADVANCE = (0, 0, 5, 10, 20, 35, 55, 0)


class _SearchTimeout(Exception):
    pass


def _square_bonuses(piece, rank, file):
    center = _CENTER[rank] + _CENTER[file]
    return {
        "p": _PAWN_ADVANCE[rank] + 4 * _CENTER[file],
        "n": 10 * center,
        "b": 5 * center,
        "r": 15 * (rank == 6) + 2 * _CENTER[file],
        "q": 3 * center,
        "k": -5 * rank - 4 * _CENTER[file],
    }[piece]


# Tables are indexed from White's side. Black's ranks are mirrored.
_PIECE_SQUARE = {
    piece: tuple(_square_bonuses(piece, rank, file)
                 for rank in range(8) for file in range(8))
    for piece in _MATERIAL
}


def _evaluate(board):
    """Return the score in centipawns from the side to move's perspective."""
    score = 0
    for square, piece in enumerate(board.squares):
        if piece is None:
            continue
        kind = piece.lower()
        white = piece.isupper()
        relative_square = square if white else square ^ 56
        value = _MATERIAL[kind] + _PIECE_SQUARE[kind][relative_square]
        score += value if white else -value
    return score if board.turn == "w" else -score


def _victim(board, move):
    victim = board.squares[move.to]
    if victim is None and move.to == board.ep and board.squares[move.frm] in "Pp":
        return "p"
    return victim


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


def _is_draw(board):
    return board.halfmove >= 100 or board.is_threefold() or board.is_insufficient_material()


def _search(board, depth, ply, alpha, beta, killers, deadline=None):
    """Search captures at the horizon and allow all legal replies to check."""
    if deadline is not None and monotonic() >= deadline:
        raise _SearchTimeout

    draw = _is_draw(board)
    at_horizon = depth <= 0
    captures_only = at_horizon and not board.in_check()
    best = -_MATE
    if captures_only and not draw:
        best = _evaluate(board)
        alpha = max(alpha, best)

    # Even a stand-pat cutoff needs one legal move to rule out stalemate.
    probe_only = draw or (captures_only and (alpha >= beta or depth <= -_QUIESCENCE_DEPTH))
    moves = board.pseudo_moves()
    if not probe_only:
        moves = _ordered_moves(board, moves, killers.get(ply) if depth > 0 else None)

    white = board.turn == "w"
    has_legal_move = False
    for move in moves:
        capture = _victim(board, move) is not None
        search_move = not probe_only and (capture or not captures_only)
        board.push(move, _record=search_move)
        try:
            if board.is_attacked(board.king_sq(white), not white):
                continue
            has_legal_move = True
            if draw:
                return 0
            if not search_move:
                return best  # Captures precede quiet moves in the ordered list.
            score = -_search(board, depth - 1, ply + 1, -beta, -alpha, killers, deadline)
        finally:
            board.pop(_record=search_move)

        best = max(best, score)
        alpha = max(alpha, score)
        if alpha >= beta:
            if depth > 0 and not capture and move.promo is None:
                killers[ply] = move
            break
    if not has_legal_move:
        # Prefer delivering mate sooner and delaying an unavoidable loss.
        return ply - _MATE if board.in_check() else 0
    return best


def _search_root(board, moves, depth, deadline=None):
    killers = {}
    best_move = moves[0]
    best_score = -_MATE
    for move in moves:
        board.push(move)
        try:
            score = -_search(board, depth - 1, 1, -_MATE, -best_score, killers, deadline)
        finally:
            board.pop()

        if score > best_score:
            best_move, best_score = move, score
    return best_move


def choose_move(board: Board, depth: int = 3, time_limit: float | None = None) -> Move | None:
    """Return a best legal move, or None when the game is over.

    A time limit in seconds enables iterative deepening. If depth one cannot
    finish in time, return the first ordered legal move.
    """
    deadline = None if time_limit is None else monotonic() + time_limit
    moves = board.legal_moves()
    if not moves or _is_draw(board):
        return None

    moves = _ordered_moves(board, moves)
    depth = max(1, depth)
    if deadline is None:
        return _search_root(board, moves, depth)

    best_move = moves[0]
    for iteration in range(1, depth + 1):
        if monotonic() >= deadline:
            break
        try:
            move = _search_root(board, moves, iteration, deadline)
        except _SearchTimeout:
            break
        best_move = move
        # Search the previous iteration's principal move first at the root.
        moves.remove(best_move)
        moves.insert(0, best_move)
    return best_move


if __name__ == "__main__":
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
    assert _search(mate, 0, 1, -_MATE, _MATE, {}) < _search(
        mate, 0, 3, -_MATE, _MATE, {}
    )

    draw = Board("7k/8/6K1/8/8/8/8/8 b - - 0 1")
    assert choose_move(draw) is None
    assert _search(draw, 0, 1, -_MATE, _MATE, {}) == 0

    print("Self-test passed.")
