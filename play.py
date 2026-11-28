"""CLI chess. Usage:
  python play.py                 # you (White) vs AI
  python play.py --color b       # you play Black
  python play.py --ai-vs-ai      # watch AI play itself
  python play.py --depth 4 --time 3
  python play.py --fen "<FEN>"   # start from a position
"""
import argparse
import time

from engine import Board
from ai import choose_move

HELP = "e2e4 / Nf3 / O-O, 'moves', 'history', 'fen', 'pgn', 'undo', 'quit'"


def pgn_text(sans, result, white, black):
    parts = []
    for i, s in enumerate(sans):
        parts.append((f"{i // 2 + 1}. " if i % 2 == 0 else "") + s)
    return f'[White "{white}"]\n[Black "{black}"]\n[Result "{result}"]\n\n' + " ".join(parts + [result])


def history_text(sans):
    rows = []
    for i in range(0, len(sans), 2):
        rows.append(f"{i // 2 + 1:>3}. {sans[i]:<8} {sans[i + 1] if i + 1 < len(sans) else ''}")
    return "\n".join(rows) or "(no moves yet)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--color", choices="wb", default="w")
    ap.add_argument("--depth", type=int, default=3)
    ap.add_argument("--time", type=float, default=None, help="AI time limit per move in seconds")
    ap.add_argument("--fen", default=None, help="start from this FEN")
    ap.add_argument("--ai-vs-ai", action="store_true")
    ap.add_argument("--max-moves", type=int, default=300, help="ply cap for ai-vs-ai")
    a = ap.parse_args()

    b = Board(a.fen) if a.fen else Board()
    sans = []
    names = ("AI", "AI") if a.ai_vs_ai else (("You", "AI") if a.color == "w" else ("AI", "You"))
    ply = 0
    while not b.is_game_over() and ply < a.max_moves:
        print("\n" + str(b))
        side = "White" if b.turn == "w" else "Black"
        if b.in_check():
            print(f"{side} is in check!")
        if a.ai_vs_ai or b.turn != a.color:
            t = time.time()
            m = choose_move(b, a.depth, a.time)
            prefix = f"{b.fullmove}." if b.turn == "w" else f"{b.fullmove}..."
            print(f"{prefix} {side} (AI) plays {b.san(m)}  [{time.time() - t:.1f}s]")
        else:
            txt = input(f"{side} to move ({HELP}): ").strip()
            if txt == "quit":
                return
            if txt == "moves":
                print(" ".join(b.san(m) for m in b.legal_moves()))
                continue
            if txt == "history":
                print(history_text(sans))
                continue
            if txt == "fen":
                print(b.fen())
                continue
            if txt == "pgn":
                print(pgn_text(sans, b.result(), *names))
                continue
            if txt == "undo":
                if len(b.history) >= 2:
                    b.pop(); b.pop(); del sans[-2:]; ply -= 2
                continue
            m = b.parse_move(txt)
            if m is None:
                print("Illegal or unrecognized move. Type 'moves' to list legal moves.")
                continue
        sans.append(b.san(m))
        b.push(m)
        ply += 1
    print("\n" + str(b))
    print(f"Result: {b.result()} - {b.outcome_text() if b.is_game_over() else 'ply cap reached'}")
    print("\n" + pgn_text(sans, b.result(), *names))


if __name__ == "__main__":
    main()
