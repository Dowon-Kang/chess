// Runs the Python engine + AI inside a Web Worker via Pyodide, so the UI never freezes.
importScripts("https://cdn.jsdelivr.net/pyodide/v0.27.2/full/pyodide.js");

const BRIDGE = `
import json
from engine import Board, Move
from ai import choose_move

board = Board()
sans = []          # SAN of every move played, parallel to board.history
start_fen = None   # set when the game started from a custom position
start = (1, False) # (fullmove number, black moves first) of the starting position

def captured():
    # Each history entry is (move, piece, captured, ..., ep_capture_square).
    out = []
    for entry in board.history:
        piece, victim, ep_sq = entry[1], entry[2], entry[7]
        if victim:
            out.append(victim)
        elif ep_sq is not None:
            out.append("p" if piece.isupper() else "P")
    return out

def state():
    legal = [str(m) for m in board.legal_moves()]
    last = board.history[-1][0] if board.history else None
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
        "captured": captured(),
        "startMove": start[0],
        "blackFirst": start[1],
    })

def _push(m):
    sans.append(board.san(m))
    board.push(m)

def new_game(fen=None):
    global board, sans, start_fen, start
    if fen:
        test = Board(fen)              # raises on a malformed FEN, keeping the current game
        if test.squares.count("K") != 1 or test.squares.count("k") != 1:
            raise ValueError("FEN must have exactly one king per side")
        board = test
    else:
        board = Board()
    start_fen = board.fen() if fen else None
    start = (board.fullmove, board.turn == "b")
    sans = []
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
    for _ in range(min(n, len(board.history))):
        board.pop(); sans.pop()
    return state()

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
    else if (data.cmd === "pgn") out = { text: py.runPython(`pgn(${q(data.white)}, ${q(data.black)})`) };
    postMessage({ type: "result", id: data.id, ...out });
  } catch (e) {
    postMessage({ type: "result", id: data.id, error: String(e) });
  }
};
