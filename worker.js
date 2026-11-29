// Runs the Python engine + AI inside a Web Worker via Pyodide, so the UI never freezes.
importScripts("https://cdn.jsdelivr.net/pyodide/v0.27.2/full/pyodide.js");

const BRIDGE = `
import json
from engine import Board, Move
from ai import choose_move, evaluate_position, analyze_move

board = Board()
sans = []          # SAN of every move played
played = []        # Move objects of every move played (same order as sans)
start_fen = None   # set when the game started from a custom position
start = (1, False) # (fullmove number, black moves first) of the starting position

def state():
    legal = [str(m) for m in board.legal_moves()]
    last = played[-1] if played else None
    return json.dumps({
        "squares": board.squares,
        "turn": board.turn,
        "legal": legal,
        "check": board.in_check(),
        "over": board.is_game_over(),
        "outcome": board.outcome_text(),
        "result": board.result(),
        "last": str(last) if last else None,
        "sans": sans,
        "fen": board.fen(),
        "captured": board.captured_pieces(),
        "startMove": start[0],
        "blackFirst": start[1],
        "startFen": start_fen,                  # for autosave: start position + moves rebuild the game
        "moves": [str(m) for m in played],
    })

def _push(m):
    sans.append(board.san(m))
    played.append(m)
    board.push(m)

def _check_position(b):
    if b.squares.count("K") != 1 or b.squares.count("k") != 1:
        raise ValueError("FEN must have exactly one king per side")
    if any(b.squares[i] in ("P", "p") for i in list(range(8)) + list(range(56, 64))):
        raise ValueError("FEN has a pawn on the first or last rank")
    w = b.turn == "w"
    if b.is_attacked(b.king_sq(not w), w):
        raise ValueError("the side not to move is in check")

def new_game(fen=None):
    # Build and validate the new position fully before touching the current game,
    # so a rejected FEN leaves the worker and the page showing the same position.
    global board, sans, played, start_fen, start
    new = Board(fen) if fen else Board()
    if fen:
        _check_position(new)
    board, sans, played = new, [], []
    start_fen = new.fen() if fen else None
    start = (new.fullmove, new.turn == "b")
    return state()

def play(uci):
    m = Move.from_uci(uci)
    if m not in board.legal_moves():
        raise ValueError("illegal move " + uci)
    _push(m)
    return state()

def ai(depth, time_limit, skill=0):
    m = choose_move(board, depth, time_limit if time_limit > 0 else None, skill if skill > 0 else None)
    _push(m)
    return state()

def restore(fen, moves):
    # Rebuild a saved game (start position + UCI moves) on a scratch board first;
    # any illegal move rejects the save without touching the current game.
    global board, sans, played, start_fen, start
    new = Board(fen) if fen else Board()
    if fen:
        _check_position(new)
    first = (new.fullmove, new.turn == "b")
    new_sans, new_played = [], []
    for uci in moves:
        m = Move.from_uci(uci)
        if m not in new.legal_moves():
            raise ValueError("saved move is illegal: " + uci)
        new_sans.append(new.san(m)); new_played.append(m); new.push(m)
    board, sans, played = new, new_sans, new_played
    start_fen = Board(fen).fen() if fen else None
    start = first
    return state()

def hint(time_limit):
    # Suggested move for the side to move; the board is left as it was (choose_move's contract).
    m = choose_move(board, 12, time_limit)
    if m is None:
        return json.dumps(None)
    return json.dumps({"uci": str(m), "san": board.san(m)})

def analyze(uci, time_limit):
    # Judge a move in the current position BEFORE it is played (analyze_move's contract).
    return json.dumps(analyze_move(board, Move.from_uci(uci), time_limit))

def analyze_at(k, time_limit):
    # Judge the k-th move of this game for the review: rebuild the position before it
    # on a scratch board (repetition history included) so the live game is untouched.
    if not 0 <= k < len(played):
        return json.dumps(None)
    b = Board(start_fen) if start_fen else Board()
    for m in played[:k]:
        b.push(m)
    try:
        return json.dumps(analyze_move(b, played[k], time_limit))
    except ValueError:            # the position before it was already a finished game
        return json.dumps(None)

def undo(n):
    for _ in range(min(n, len(played))):
        board.pop(); sans.pop(); played.pop()
    return state()

import re as _re

def _pgn_tokens(text):
    # Movetext tokens of the first game: drops tags, {comments}, ;comments,
    # (variations), $NAGs, move numbers, !? annotations and the result.
    tags = dict(_re.findall(r'\\[\\s*(\\w+)\\s+"([^"]*)"\\s*\\]', text))
    body = _re.sub(r'\\[[^\\]]*\\]', ' ', text)
    body = _re.sub(r'\\{[^}]*\\}', ' ', body)
    body = _re.sub(r';[^\\n]*', ' ', body)
    while True:                                   # nested variations, innermost first
        stripped = _re.sub(r'\\([^()]*\\)', ' ', body)
        if stripped == body:
            break
        body = stripped
    body = _re.sub(r'\\$\\d+', ' ', body)
    tokens = []
    for tok in body.split():
        tok = _re.sub(r'^\\d+\\.(\\.\\.)?', '', tok)  # "12." "12..." glued to the move
        tok = tok.rstrip('!?')
        if not tok or tok in ('1-0', '0-1', '1/2-1/2', '*') or _re.fullmatch(r'\\d+\\.*', tok):
            continue
        tokens.append(tok)
    return tags, tokens

def _norm(san):
    return san.replace('+', '').replace('#', '').replace('0-0-0', 'O-O-O').replace('0-0', 'O-O')

def _find_move(b, tok):
    want = _norm(tok)
    legal = b.legal_moves()
    for m in legal:                               # exact SAN first
        if _norm(b.san(m)) == want:
            return m
    loose = _re.sub(r'([a-h][18])([QRBN])$', r'\\1=\\2', want)   # "e8Q" -> "e8=Q"
    for m in legal:
        if _norm(b.san(m)) == loose:
            return m
    return b.parse_move(loose)                    # over-disambiguated or UCI-style moves

def load_pgn(text):
    # Parse and play the whole game on a fresh board first, so a bad PGN never
    # touches the current game.
    global board, sans, played, start_fen, start
    tags, tokens = _pgn_tokens(text)
    fen = tags.get('FEN') if tags.get('SetUp', '1') == '1' else None
    new = Board(fen) if fen else Board()
    if fen:
        _check_position(new)
    first_move, black_first = new.fullmove, new.turn == 'b'
    new_sans, new_played = [], []
    for i, tok in enumerate(tokens):
        m = _find_move(new, tok)
        if m is None:
            pos = i + (1 if black_first else 0)
            num = first_move + pos // 2
            raise ValueError(f"{num}{'...' if pos % 2 else '.'} {tok}: 이 국면에서 둘 수 없는 수예요")
        new_sans.append(new.san(m)); new_played.append(m); new.push(m)
    if not new_sans and not fen:
        raise ValueError("PGN에서 수를 찾지 못했어요")
    board, sans, played = new, new_sans, new_played
    start_fen = fen and Board(fen).fen()
    start = (first_move, black_first)
    return state()

def frame(n):
    # Position after the first n moves of this game, for the replay view.
    # Rebuilt from the start position so the live board is never touched.
    b = Board(start_fen) if start_fen else Board()
    moves = played[:max(0, n)]
    for m in moves:
        b.push(m, _record=False)
    return json.dumps({
        "squares": b.squares,
        "turn": b.turn,
        "check": b.in_check(),
        "last": str(moves[-1]) if moves else None,
        "captured": b.captured_pieces(),
    })

def pv_frames(n, ucis_json):
    # Positions along an engine line (UCI list) starting after the first n game moves.
    # Stops at the first move that is not legal there; the live board is never touched.
    b = Board(start_fen) if start_fen else Board()
    for m in played[:max(0, n)]:
        b.push(m, _record=False)
    out = []
    for u in json.loads(ucis_json):
        m = next((x for x in b.legal_moves() if str(x) == u), None)
        if m is None:
            break
        san = b.san(m)
        b.push(m, _record=False)
        out.append({"squares": b.squares, "turn": b.turn, "check": b.in_check(), "last": u,
                    "captured": b.captured_pieces(), "san": san})
    return json.dumps(out)

def pgn(white, black):
    moves = []
    num, black_first = start
    seq = (["..."] if black_first else []) + sans
    for i in range(0, len(seq), 2):
        n = num + i // 2
        w = seq[i]; b = seq[i + 1] if i + 1 < len(seq) else ""
        moves.append(f"{n}... {b}" if w == "..." else f"{n}. {w}" + (f" {b}" if b else ""))
    result = board.result()
    headers = [("Event", "Casual Game"), ("Site", "https://dowon-kang.github.io/chess/"),
               ("White", white), ("Black", black), ("Result", result)]
    if start_fen:
        headers += [("SetUp", "1"), ("FEN", start_fen)]
    head = "\\n".join(f'[{k} "{v}"]' for k, v in headers)
    return head + "\\n\\n" + " ".join(moves + [result])
`;

let py = null;

async function init() {
  py = await loadPyodide();
  for (const f of ["engine.py", "ai.py"]) {
    const src = await (await fetch(f, { cache: "no-cache" })).text();
    py.FS.writeFile(f, src);
  }
  py.runPython(BRIDGE);
  postMessage({ type: "ready", state: JSON.parse(py.runPython("state()")) });
}

const ready = init().catch((e) => postMessage({ type: "error", error: String(e) }));

onmessage = async ({ data }) => {
  await ready;
  try {
    const call = (expr) => JSON.parse(py.runPython(expr));
    const q = JSON.stringify;
    let out;
    if (data.cmd === "new") out = { state: call(`new_game(${data.fen ? q(data.fen) : "None"})`) };
    else if (data.cmd === "play") out = { state: call(`play(${q(data.uci)})`) };
    else if (data.cmd === "ai") out = { state: call(`ai(${data.depth | 0}, ${+data.time || 0}, ${data.skill | 0})`) };
    else if (data.cmd === "undo") out = { state: call(`undo(${data.n | 0})`) };
    else if (data.cmd === "frame") out = { frame: call(`frame(${data.n | 0})`) };
    else if (data.cmd === "pvframes") out = { frames: call(`pv_frames(${data.n | 0}, ${JSON.stringify(JSON.stringify(data.pv || []))})`) };
    else if (data.cmd === "pgnload") out = { state: call(`load_pgn(${q(data.text)})`) };
    else if (data.cmd === "restore") out = { state: call(`restore(${data.fen ? q(data.fen) : "None"}, ${q(data.moves)})`) };
    else if (data.cmd === "hint") out = { hint: call(`hint(${+data.time || 0.5})`) };
    else if (data.cmd === "eval") out = { eval: py.runPython("evaluate_position(board)") };   // centipawns, White's view
    else if (data.cmd === "analyze") out = { analysis: call(`analyze(${q(data.uci)}, ${+data.time || 0.3})`) };
    else if (data.cmd === "analyze_at") out = { analysis: call(`analyze_at(${data.k | 0}, ${+data.time || 0.15})`) };
    else if (data.cmd === "pgn") out = { text: py.runPython(`pgn(${q(data.white)}, ${q(data.black)})`) };
    else throw new Error("unknown command: " + data.cmd);
    postMessage({ type: "result", id: data.id, ...out });
  } catch (e) {
    postMessage({ type: "result", id: data.id, error: String(e) });
  }
};
