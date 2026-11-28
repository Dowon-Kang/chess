"""Chess engine: board representation, legal move generation, game-end detection."""

KNIGHT = [(1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2)]
KING = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
ROOK_D = [(1, 0), (-1, 0), (0, 1), (0, -1)]
BISHOP_D = [(1, 1), (1, -1), (-1, 1), (-1, -1)]
FILES = "abcdefgh"


def sq_name(i):
    return FILES[i % 8] + str(i // 8 + 1)


def parse_sq(s):
    return (int(s[1]) - 1) * 8 + FILES.index(s[0])


class Move:
    __slots__ = ("frm", "to", "promo")

    def __init__(self, frm, to, promo=None):
        self.frm, self.to, self.promo = frm, to, promo

    def __eq__(self, o):
        return isinstance(o, Move) and (self.frm, self.to, self.promo) == (o.frm, o.to, o.promo)

    def __hash__(self):
        return hash((self.frm, self.to, self.promo))

    def __str__(self):
        return sq_name(self.frm) + sq_name(self.to) + (self.promo or "")

    __repr__ = __str__

    @staticmethod
    def from_uci(s):
        return Move(parse_sq(s[0:2]), parse_sq(s[2:4]), s[4] if len(s) > 4 else None)


def _white(p):
    return p.isupper()


class Board:
    def __init__(self, fen="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"):
        self.set_fen(fen)

    # ---------- setup ----------
    def set_fen(self, fen):
        parts = fen.split()
        self.squares = [None] * 64
        for r, row in enumerate(parts[0].split("/")):
            f = 0
            for ch in row:
                if ch.isdigit():
                    f += int(ch)
                else:
                    self.squares[(7 - r) * 8 + f] = ch
                    f += 1
        self.turn = parts[1]
        self.castling = "" if parts[2] == "-" else parts[2]
        self.ep = None if parts[3] == "-" else parse_sq(parts[3])
        self.halfmove = int(parts[4]) if len(parts) > 4 else 0
        self.fullmove = int(parts[5]) if len(parts) > 5 else 1
        self.history = []
        self.positions = [self._key()]

    def _key(self):
        return (tuple(self.squares), self.turn, self.castling, self.ep)

    def fen(self) -> str:
        """Return the current position as a six-field FEN."""
        ranks = []
        for start in range(56, -1, -8):
            rank = []
            empty = 0
            for piece in self.squares[start:start + 8]:
                if piece is None:
                    empty += 1
                    continue
                if empty:
                    rank.append(str(empty))
                    empty = 0
                rank.append(piece)
            if empty:
                rank.append(str(empty))
            ranks.append("".join(rank))
        placement = "/".join(ranks)
        castling = self.castling or "-"
        ep = sq_name(self.ep) if self.ep is not None else "-"
        return f"{placement} {self.turn} {castling} {ep} {self.halfmove} {self.fullmove}"

    # ---------- attacks ----------
    def is_attacked(self, sq, by_white):
        f, r = sq % 8, sq // 8
        s = self.squares
        # pawns
        dr = -1 if by_white else 1
        pawn = "P" if by_white else "p"
        for df in (-1, 1):
            ff, rr = f + df, r + dr
            if 0 <= ff < 8 and 0 <= rr < 8 and s[rr * 8 + ff] == pawn:
                return True
        n, k = ("N", "K") if by_white else ("n", "k")
        for df, d in KNIGHT:
            ff, rr = f + df, r + d
            if 0 <= ff < 8 and 0 <= rr < 8 and s[rr * 8 + ff] == n:
                return True
        for df, d in KING:
            ff, rr = f + df, r + d
            if 0 <= ff < 8 and 0 <= rr < 8 and s[rr * 8 + ff] == k:
                return True
        rq = ("R", "Q") if by_white else ("r", "q")
        bq = ("B", "Q") if by_white else ("b", "q")
        for dirs, sliders in ((ROOK_D, rq), (BISHOP_D, bq)):
            for df, d in dirs:
                ff, rr = f + df, r + d
                while 0 <= ff < 8 and 0 <= rr < 8:
                    p = s[rr * 8 + ff]
                    if p:
                        if p in sliders:
                            return True
                        break
                    ff += df
                    rr += d
        return False

    def king_sq(self, white):
        return self.squares.index("K" if white else "k")

    def in_check(self):
        w = self.turn == "w"
        return self.is_attacked(self.king_sq(w), not w)

    # ---------- move generation ----------
    def pseudo_moves(self):
        s = self.squares
        w = self.turn == "w"
        out = []
        for i, p in enumerate(s):
            if not p or _white(p) != w:
                continue
            f, r = i % 8, i // 8
            t = p.lower()
            if t == "p":
                d = 1 if w else -1
                start, last = (1, 7) if w else (6, 0)
                one = i + 8 * d
                if 0 <= one < 64 and s[one] is None:
                    self._add_pawn(out, i, one, last)
                    two = one + 8 * d
                    if r == start and s[two] is None:
                        out.append(Move(i, two))
                for df in (-1, 1):
                    ff = f + df
                    if not 0 <= ff < 8:
                        continue
                    to = (r + d) * 8 + ff
                    q = s[to]
                    if (q and _white(q) != w) or to == self.ep:
                        self._add_pawn(out, i, to, last)
            elif t in "nk":
                for df, d in (KNIGHT if t == "n" else KING):
                    ff, rr = f + df, r + d
                    if 0 <= ff < 8 and 0 <= rr < 8:
                        q = s[rr * 8 + ff]
                        if not q or _white(q) != w:
                            out.append(Move(i, rr * 8 + ff))
            else:
                dirs = ROOK_D if t == "r" else BISHOP_D if t == "b" else ROOK_D + BISHOP_D
                for df, d in dirs:
                    ff, rr = f + df, r + d
                    while 0 <= ff < 8 and 0 <= rr < 8:
                        q = s[rr * 8 + ff]
                        if q and _white(q) == w:
                            break
                        out.append(Move(i, rr * 8 + ff))
                        if q:
                            break
                        ff += df
                        rr += d
        # castling
        base = 0 if w else 56
        K, Q = ("K", "Q") if w else ("k", "q")
        if s[base + 4] == ("K" if w else "k") and not self.is_attacked(base + 4, not w):
            if K in self.castling and s[base + 5] is None and s[base + 6] is None \
                    and s[base + 7] == ("R" if w else "r") \
                    and not self.is_attacked(base + 5, not w) and not self.is_attacked(base + 6, not w):
                out.append(Move(base + 4, base + 6))
            if Q in self.castling and s[base + 3] is None and s[base + 2] is None and s[base + 1] is None \
                    and s[base] == ("R" if w else "r") \
                    and not self.is_attacked(base + 3, not w) and not self.is_attacked(base + 2, not w):
                out.append(Move(base + 4, base + 2))
        return out

    @staticmethod
    def _add_pawn(out, frm, to, last_rank):
        if to // 8 == last_rank:
            for pr in "qrbn":
                out.append(Move(frm, to, pr))
        else:
            out.append(Move(frm, to))

    def legal_moves(self):
        res = []
        w = self.turn == "w"
        for m in self.pseudo_moves():
            self.push(m, _record=False)
            if not self.is_attacked(self.king_sq(w), not w):
                res.append(m)
            self.pop(_record=False)
        return res

    # ---------- make / unmake ----------
    def push(self, m, _record=True):
        s = self.squares
        p = s[m.frm]
        captured = s[m.to]
        undo = (m, p, captured, self.castling, self.ep, self.halfmove, self.fullmove, None)
        ep_cap = None
        w = _white(p)
        if p.lower() == "p" and m.to == self.ep and captured is None:
            ep_cap = m.to - 8 if w else m.to + 8
            captured = s[ep_cap]
            s[ep_cap] = None
            undo = undo[:7] + (ep_cap,)
        s[m.to] = (m.promo.upper() if w else m.promo) if m.promo else p
        s[m.frm] = None
        if p.lower() == "k" and abs(m.to - m.frm) == 2:  # castling rook
            if m.to > m.frm:
                s[m.frm + 1], s[m.frm + 3] = s[m.frm + 3], None
            else:
                s[m.frm - 1], s[m.frm - 4] = s[m.frm - 4], None
        # castling rights
        c = self.castling
        for sq, rights in ((4, "KQ"), (60, "kq"), (0, "Q"), (7, "K"), (56, "q"), (63, "k")):
            if m.frm == sq or m.to == sq:
                for ch in rights:
                    c = c.replace(ch, "")
        self.castling = c
        self.ep = (m.frm + m.to) // 2 if p.lower() == "p" and abs(m.to - m.frm) == 16 else None
        self.halfmove = 0 if (p.lower() == "p" or captured) else self.halfmove + 1
        if not w:
            self.fullmove += 1
        self.turn = "b" if w else "w"
        self.history.append(undo)
        if _record:
            self.positions.append(self._key())

    def pop(self, _record=True):
        m, p, captured, self.castling, self.ep, self.halfmove, self.fullmove, ep_cap = self.history.pop()
        s = self.squares
        s[m.frm] = p
        s[m.to] = captured
        if ep_cap is not None:
            s[m.to] = None
            s[ep_cap] = "p" if _white(p) else "P"
        if p.lower() == "k" and abs(m.to - m.frm) == 2:
            if m.to > m.frm:
                s[m.frm + 3], s[m.frm + 1] = s[m.frm + 1], None
            else:
                s[m.frm - 4], s[m.frm - 1] = s[m.frm - 1], None
        self.turn = "w" if _white(p) else "b"
        if _record:
            self.positions.pop()
        return m

    def captured_pieces(self) -> list[str]:
        """Return the captured piece letters in the order they were taken."""
        captures = []
        for _, piece, victim, _, _, _, _, ep_square in self.history:
            if ep_square is not None:
                victim = "p" if _white(piece) else "P"
            if victim is not None:
                captures.append(victim)
        return captures

    # ---------- game end ----------
    def is_checkmate(self):
        return self.in_check() and not self.legal_moves()

    def is_stalemate(self):
        return not self.in_check() and not self.legal_moves()

    def is_insufficient_material(self):
        pieces = [p for p in self.squares if p and p.lower() != "k"]
        if not pieces:
            return True
        if len(pieces) == 1 and pieces[0].lower() in "nb":
            return True
        return False

    def is_threefold(self):
        return self.positions.count(self.positions[-1]) >= 3

    def is_game_over(self):
        return (not self.legal_moves() or self.halfmove >= 100
                or self.is_threefold() or self.is_insufficient_material())

    def result(self):
        if self.is_checkmate():
            return "0-1" if self.turn == "w" else "1-0"
        if self.is_game_over():
            return "1/2-1/2"
        return "*"

    def outcome_text(self):
        if self.is_checkmate():
            return ("Black" if self.turn == "w" else "White") + " wins by checkmate"
        if self.is_stalemate():
            return "Draw by stalemate"
        if self.is_insufficient_material():
            return "Draw by insufficient material"
        if self.is_threefold():
            return "Draw by threefold repetition"
        if self.halfmove >= 100:
            return "Draw by 50-move rule"
        return "In progress"

    # ---------- display / parsing ----------
    def san(self, move: Move) -> str:
        """Format a legal move in the current position as standard algebraic notation."""
        moving_piece = self.squares[move.frm]
        piece = moving_piece.upper()
        origin = sq_name(move.frm)
        if piece == "K" and abs(move.to - move.frm) == 2:
            notation = "O-O" if move.to > move.frm else "O-O-O"
        else:
            capture = self.squares[move.to] is not None or (piece == "P" and move.to == self.ep)
            if piece == "P":
                notation = origin[0] if capture else ""
            else:
                notation = piece
                alternatives = [
                    sq_name(other.frm) for other in self.legal_moves()
                    if other.to == move.to and other.frm != move.frm
                    and self.squares[other.frm] == moving_piece
                ]
                if alternatives:
                    if all(square[0] != origin[0] for square in alternatives):
                        notation += origin[0]
                    elif all(square[1] != origin[1] for square in alternatives):
                        notation += origin[1]
                    else:
                        notation += origin
            if capture:
                notation += "x"
            notation += sq_name(move.to)
            if move.promo:
                notation += "=" + move.promo.upper()

        self.push(move, _record=False)
        try:
            if self.in_check():
                notation += "+" if self.legal_moves() else "#"
        finally:
            self.pop(_record=False)
        return notation

    def __str__(self):
        rows = []
        for r in range(7, -1, -1):
            rows.append(f"{r + 1} " + " ".join(self.squares[r * 8 + f] or "." for f in range(8)))
        rows.append("  a b c d e f g h")
        return "\n".join(rows)

    def parse_move(self, text):
        """Accept UCI (e2e4, e7e8q) or simple SAN-ish (e4, Nf3, O-O). Returns legal Move or None."""
        text = text.strip().replace("x", "").replace("+", "").replace("#", "")
        legal = self.legal_moves()
        if text in ("O-O", "0-0", "O-O-O", "0-0-0"):
            long_ = len(text) == 5
            for m in legal:
                if self.squares[m.frm].lower() == "k" and m.to - m.frm == (-2 if long_ else 2):
                    return m
            return None
        if len(text) >= 4 and text[0] in FILES and text[1].isdigit() and text[2] in FILES:
            try:
                m = Move.from_uci(text.lower())
            except (ValueError, IndexError):
                return None
            return m if m in legal else None
        # SAN: [Piece][from-hint]dest[=promo]
        promo = None
        if "=" in text:
            text, promo = text.split("=")
            promo = promo.lower()
        piece = "P"
        if text and text[0] in "NBRQK":
            piece, text = text[0], text[1:]
        if len(text) < 2:
            return None
        try:
            dest = parse_sq(text[-2:])
        except (ValueError, IndexError):
            return None
        hint = text[:-2]
        cands = []
        for m in legal:
            p = self.squares[m.frm].upper()
            if p != piece or m.to != dest:
                continue
            if piece == "P" and m.promo != (promo or ("q" if m.promo else None)):
                continue
            n = sq_name(m.frm)
            if all(h in n for h in hint):
                cands.append(m)
        return cands[0] if len(cands) == 1 else None


def perft(b, depth):
    if depth == 0:
        return 1
    n = 0
    for m in b.legal_moves():
        b.push(m, _record=False)
        n += perft(b, depth - 1)
        b.pop(_record=False)
    return n


if __name__ == "__main__":
    start = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    board = Board()
    assert board.fen() == start
    board.push(Move.from_uci("e2e4"))
    assert board.fen() == "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"
    board.pop()
    assert board.fen() == start

    cases = [
        (start, "e2e4", "e4"),
        (start, "g1f3", "Nf3"),
        ("1n2kn2/8/8/8/8/8/8/7K b - - 0 1", "b8d7", "Nbd7"),
        ("7k/8/8/8/8/4R3/8/K3R3 w - - 0 1", "e1e2", "R1e2"),
        ("7k/8/8/8/8/1N6/8/1N2KN2 w - - 0 1", "b1d2", "Nb1d2"),
        ("4r2k/8/8/8/8/8/R3R3/4K3 w - - 0 1", "a2d2", "Rd2"),
        ("7k/8/8/3p4/4P3/8/8/6K1 w - - 0 1", "e4d5", "exd5"),
        ("7k/8/8/3pP3/8/8/8/6K1 w - d6 0 42", "e5d6", "exd6"),
        ("8/4P3/7k/8/8/8/8/6K1 w - - 0 1", "e7e8q", "e8=Q"),
        ("4r2k/3P4/8/8/8/8/8/6K1 w - - 0 1", "d7e8q", "dxe8=Q+"),
        ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 12 33", "e1g1", "O-O"),
        ("4k3/8/8/8/8/8/8/R3K3 w Q - 0 1", "e1c1", "O-O-O"),
        ("7k/5Q2/6K1/8/8/8/8/8 w - - 0 1", "f7g7", "Qg7#"),
        ("6k1/8/8/8/3Pp3/8/8/7K b - d3 0 42", "e4d3", "exd3"),
    ]
    for fen, uci, expected in cases:
        board = Board(fen)
        move = Move.from_uci(uci)
        assert move in board.legal_moves(), (fen, uci)
        actual = board.san(move)
        assert actual == expected, (fen, uci, expected, actual)
        assert board.fen() == fen and not board.history and board.positions == [board._key()]
        board.push(move)
        restored = Board(board.fen())
        assert restored._key() == board._key()
        assert (restored.halfmove, restored.fullmove) == (board.halfmove, board.fullmove)
        assert restored.legal_moves() == board.legal_moves()
    board = Board("4r2k/3P4/8/3pP3/8/8/8/6K1 w - d6 0 1")
    for uci, captures in (("e5d6", ["p"]), ("h8h7", ["p"]), ("d7e8q", ["p", "r"])):
        move = Move.from_uci(uci)
        assert move in board.legal_moves()
        board.push(move)
        assert board.captured_pieces() == captures
    board.pop()
    promotion = Move.from_uci("d7d8q")
    assert promotion in board.legal_moves()
    board.push(promotion)
    assert board.captured_pieces() == ["p"]
    for _ in range(3):
        board.pop()
    assert board.captured_pieces() == []

    board = Board("6k1/8/8/8/3Pp3/8/8/7K b - d3 0 42")
    move = Move.from_uci("e4d3")
    assert move in board.legal_moves()
    board.push(move)
    assert board.captured_pieces() == ["P"]
    print("SAN, FEN, and capture self-tests passed.")
