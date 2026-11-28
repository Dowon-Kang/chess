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
