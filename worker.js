// Runs the Python engine + AI inside a Web Worker via Pyodide, so the UI never freezes.
importScripts("https://cdn.jsdelivr.net/pyodide/v0.27.2/full/pyodide.js");

const BRIDGE = `
import json
from engine import Board, Move
from ai import choose_move

board = Board()
sans = []          # SAN of every move played, parallel to board.history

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
    })

def _push(m):
    sans.append(board.san(m))
    board.push(m)

def new_game():
    global board, sans
    board = Board(); sans = []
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
    for i, s in enumerate(sans):
        moves.append((f"{i // 2 + 1}. " if i % 2 == 0 else "") + s)
    result = board.result()
    headers = [("Event", "Casual Game"), ("Site", "https://dowon-kang.github.io/chess/"),
               ("White", white), ("Black", black), ("Result", result)]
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
    if (data.cmd === "new") out = { state: call("new_game()") };
    else if (data.cmd === "play") out = { state: call(`play(${q(data.uci)})`) };
    else if (data.cmd === "ai") out = { state: call(`ai(${data.depth | 0}, ${+data.time || 0})`) };
    else if (data.cmd === "undo") out = { state: call(`undo(${data.n | 0})`) };
    else if (data.cmd === "pgn") out = { text: py.runPython(`pgn(${q(data.white)}, ${q(data.black)})`) };
    postMessage({ type: "result", id: data.id, ...out });
  } catch (e) {
    postMessage({ type: "result", id: data.id, error: String(e) });
  }
};
