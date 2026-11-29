# Engine interface (engine.py, written by Claude)
from engine import Board, Move
- Board(): standard start position. board.squares: list of 64; index = rank*8+file (a1=0, h8=63).
  Each entry is None or a piece char: 'PNBRQK' white, 'pnbrqk' black.
- board.turn: 'w' or 'b'
- board.legal_moves() -> list[Move]   (fully legal, incl. castling, en passant, promotion)
- board.push(move) / board.pop()      (make/unmake; pop undoes last push)
- board.in_check() -> bool  (side to move)
- board.is_checkmate(), board.is_stalemate(), board.is_game_over() -> bool
  (game over also covers 50-move rule, threefold repetition, insufficient material)
- Move(frm, to, promo=None); promo is lowercase 'q','r','b','n'. str(move) -> UCI e.g. 'e2e4', 'e7e8q'.

# AI (ai.py, written by Codex)
choose_move(board, depth=3) -> Move   # minimax with alpha-beta; must not leave board modified

# v2 additions (engine.py / ai.py, owned by Codex on feature/ai)
- board.san(move) -> str   # SAN for a legal move in the CURRENT position, before pushing it.
                           # e.g. 'e4', 'Nf3', 'Nbd7', 'exd5', 'e8=Q', 'O-O', 'O-O-O', with '+' for check, '#' for mate.
- board.fen() -> str       # full FEN of the current position (6 fields); Board(board.fen()) reproduces it.
- board.captured_pieces() -> list[str]   # captured piece letters in move order, including en passant. A promotion adds only its victim, if any.
- choose_move(board, depth=3, time_limit=None) -> Move
    depth: maximum search depth. time_limit: seconds (float) or None.
    With time_limit, use iterative deepening up to `depth` and return the best move from the last completed iteration.
    Must still leave the board unchanged. Existing call choose_move(board, depth) keeps working.
- evaluate_position(board) -> int   # centipawns from White's perspective after a one-ply search with quiescence. Draws score 0, and mate scores near +/-100000 encode mate distance. Leaves the board unchanged.
