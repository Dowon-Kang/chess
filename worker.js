// Runs the Python engine + AI inside a Web Worker via Pyodide, so the UI never freezes.
importScripts("https://cdn.jsdelivr.net/pyodide/v0.27.2/full/pyodide.js");

const BRIDGE = `
import json
from engine import Board, Move
from ai import choose_move

board = Board()
last = None

def state():
    legal = [str(m) for m in board.legal_moves()]
    return json.dumps({
        "squares": board.squares,
        "turn": board.turn,
        "legal": legal,
        "check": board.in_check(),
        "over": board.is_game_over(),
        "outcome": board.outcome_text(),
        "last": str(last) if last else None,
        "plies": len(board.history),
    })

def new_game():
    global board, last
    board = Board(); last = None
    return state()

def play(uci):
    global last
    m = Move.from_uci(uci)
    if m not in board.legal_moves():
        raise ValueError("illegal move " + uci)
    board.push(m); last = m
    return state()

def ai(depth):
    global last
    m = choose_move(board, depth)
    board.push(m); last = m
    return json.dumps({"move": str(m), "state": json.loads(state())})

def undo(n):
    global last
    for _ in range(min(n, len(board.history))):
        board.pop()
    last = board.history[-1][0] if board.history else None
    return state()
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
    let out;
    if (data.cmd === "new") out = { state: call("new_game()") };
    else if (data.cmd === "play") out = { state: call(`play(${JSON.stringify(data.uci)})`) };
    else if (data.cmd === "ai") out = call(`ai(${data.depth | 0})`);
    else if (data.cmd === "undo") out = { state: call(`undo(${data.n | 0})`) };
    postMessage({ type: "result", id: data.id, ...out });
  } catch (e) {
    postMessage({ type: "result", id: data.id, error: String(e) });
  }
};
