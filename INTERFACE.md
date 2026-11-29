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
- choose_move(board, depth=3, time_limit=None, skill=None) -> Move | None
    depth: maximum search depth. time_limit: seconds (float) or None.
    With time_limit, use iterative deepening up to the applicable depth limit and select from the last completed iteration.
    `skill` accepts `None` (the original strongest behavior) or an integer from 1 to 10. Levels 1–9 cap depth and randomly sample top moves, favoring smaller evaluation losses. Level 10 uses the full search. Levels 4–10 always take an available mate in one, even with an expired search budget. Invalid levels raise `ValueError`.
    Must still leave the board unchanged. Existing call choose_move(board, depth) keeps working.
- evaluate_position(board) -> int   # centipawns from White's perspective after a one-ply search with quiescence. Draws score 0, and mate scores near +/-100000 encode mate distance. Leaves the board unchanged.
- analyze_move(board, move, time_limit=0.3) -> dict
    `move` is a legal `Move` in the current position before pushing it. Raises `ValueError` for an illegal move or a finished game. Leaves the board unchanged.
    `best` is the best move in UCI and `best_san` is its SAN. `eval_before` is the best line's score and `eval_after` is the played line's score, both in centipawns from White's perspective with the same mate encoding as `evaluate_position`.
    `time_limit` is the search budget in seconds. Both scores use the deepest completed comparison up to depth 12, with a static comparison of legal successors if the first search times out. Analysis searches independently of the opening book.
    `loss` is the nonnegative centipawn loss for the mover. `label` is `best` at <=10, `good` at <=50, `inaccuracy` at <=100, `mistake` at <=250, or `blunder` above 250.
    `reasons` is a list of detected tactical tags, possibly empty. `hangs_piece` indicates a costly reply that takes a non-pawn piece, `misses_mate` a missed forced mate, `allows_mate` a newly allowed forced mate, and `misses_capture` a substantially better capture.
    `pv` and `pv_san` are parallel UCI and SAN lists of up to four plies from the best move in the last completed analysis. They can be shorter when the line ends or the available search data runs out. The static fallback includes the best move alone.
    `gain_reasons` describes the played move when its label is `best` or `good`, and is empty for other labels. Applicable tags are `wins_material`, `threatens_mate`, `delivers_check`, `develops`, `castles`, and `controls_center`.
