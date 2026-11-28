// Runs the Python engine + AI inside a Web Worker via Pyodide, so the UI never freezes.
importScripts("https://cdn.jsdelivr.net/pyodide/v0.27.2/full/pyodide.js");

const BRIDGE = `
import json
from engine import Board, Move
from ai import choose_move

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

def ai(depth, time_limit):
    m = choose_move(board, depth, time_limit if time_limit > 0 else None)
    _push(m)
    return state()

def undo(n):
    for _ in range(min(n, len(played))):
        board.pop(); sans.pop(); played.pop()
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
    else if (data.cmd === "ai") out = { state: call(`ai(${data.depth | 0}, ${+data.time || 0})`) };
    else if (data.cmd === "undo") out = { state: call(`undo(${data.n | 0})`) };
    else if (data.cmd === "frame") out = { frame: call(`frame(${data.n | 0})`) };
    else if (data.cmd === "pgn") out = { text: py.runPython(`pgn(${q(data.white)}, ${q(data.black)})`) };
    postMessage({ type: "result", id: data.id, ...out });
  } catch (e) {
    postMessage({ type: "result", id: data.id, error: String(e) });
  }
};
