"""CLI chess. Usage:
  python play.py                 # you (White) vs AI
  python play.py --color b       # you play Black
  python play.py --ai-vs-ai      # watch AI play itself
  python play.py --depth 3
"""
import argparse
import time

from engine import Board
from ai import choose_move


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--color", choices="wb", default="w")
    ap.add_argument("--depth", type=int, default=3)
    ap.add_argument("--ai-vs-ai", action="store_true")
    ap.add_argument("--max-moves", type=int, default=300, help="ply cap for ai-vs-ai")
    a = ap.parse_args()

    b = Board()
    ply = 0
    while not b.is_game_over() and ply < a.max_moves:
        print("\n" + str(b))
        side = "White" if b.turn == "w" else "Black"
        if b.in_check():
            print(f"{side} is in check!")
        if a.ai_vs_ai or b.turn != a.color:
            t = time.time()
            m = choose_move(b, a.depth)
            print(f"{b.fullmove}. {side} (AI) plays {m}  [{time.time() - t:.1f}s]")
        else:
            txt = input(f"{side} to move (e2e4 / Nf3 / O-O, 'moves', 'undo', 'quit'): ").strip()
            if txt == "quit":
                return
            if txt == "moves":
                print(" ".join(map(str, b.legal_moves())))
                continue
            if txt == "undo":
                if len(b.history) >= 2:
                    b.pop(); b.pop(); ply -= 2
                continue
            m = b.parse_move(txt)
            if m is None:
                print("Illegal or unrecognized move.")
                continue
        b.push(m)
        ply += 1
    print("\n" + str(b))
    print(f"Result: {b.result()} - {b.outcome_text() if b.is_game_over() else 'ply cap reached'}")


if __name__ == "__main__":
    main()
