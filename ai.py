"""Alpha-beta chess move selection for the local engine."""

from engine import Board, Move


_MATERIAL = {"p": 100, "n": 320, "b": 330, "r": 500, "q": 900, "k": 0}
_MATE = 100_000
_CENTER = (-3, -2, -1, 0, 0, -1, -2, -3)
_PAWN_ADVANCE = (0, 0, 5, 10, 20, 35, 55, 0)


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


def _ordered_moves(board):
    def priority(move):
        victim = board.squares[move.to]
        attacker = board.squares[move.frm].lower()
        if victim is None and attacker == "p" and move.frm % 8 != move.to % 8:
            victim = "p"  # A legal diagonal pawn move to an empty square is en passant.
        capture = 10 * _MATERIAL[victim.lower()] - _MATERIAL[attacker] if victim else 0
        promotion = _MATERIAL[move.promo] - _MATERIAL["p"] if move.promo else 0
        return bool(victim or move.promo), capture + promotion

    return sorted(board.legal_moves(), key=priority, reverse=True)


def _search(board, depth, ply, alpha, beta):
    """Use negamax, the symmetric form of minimax."""
    if board.is_game_over():
        return ply - _MATE if board.is_checkmate() else 0
    if depth == 0:
        return _evaluate(board)

    best = -_MATE
    for move in _ordered_moves(board):
        board.push(move)
        try:
            score = -_search(board, depth - 1, ply + 1, -beta, -alpha)
        finally:
            board.pop()

        best = max(best, score)
        alpha = max(alpha, score)
        if alpha >= beta:
            break
    return best


def choose_move(board: Board, depth: int = 3) -> Move | None:
    """Return a best legal move, or None when the game is over."""
    if board.is_game_over():
        return None

    remaining_depth = max(1, depth) - 1
    best_move = None
    best_score = -_MATE
    for move in _ordered_moves(board):
        board.push(move)
        try:
            score = -_search(board, remaining_depth, 1, -_MATE, -best_score)
        finally:
            board.pop()

        if score > best_score:
            best_move, best_score = move, score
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
    assert _search(mate, 0, 1, -_MATE, _MATE) < _search(
        mate, 0, 3, -_MATE, _MATE
    )

    draw = Board("7k/8/6K1/8/8/8/8/8 b - - 0 1")
    assert choose_move(draw) is None
    assert _search(draw, 0, 1, -_MATE, _MATE) == 0

    print("Self-test passed.")
