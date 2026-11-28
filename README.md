# ♟️ Chess

순수 Python으로 만든 터미널 체스 게임입니다. 외부 라이브러리 없이 체스 규칙 전체를 구현했고, alpha-beta minimax AI와 대국할 수 있습니다.

## 특징

- **완전한 규칙 구현**: 캐슬링, 앙파상, 프로모션, 체크·체크메이트
- **무승부 판정**: 스테일메이트, 50수 규칙, 3회 동형 반복, 기물 부족
- **perft 검증**: 표준 테스트 포지션의 수 생성 결과가 공개된 기준값과 일치
- **AI 상대**: alpha-beta 가지치기를 적용한 minimax, 탐색 깊이 조절 가능
- **편한 입력**: UCI 표기(`e2e4`)와 SAN 표기(`Nf3`, `O-O`) 모두 지원

## 🌐 브라우저에서 바로 플레이

설치 없이 아래 링크에서 바로 플레이할 수 있습니다.

**👉 https://dowon-kang.github.io/chess/**

- 기물을 클릭한 뒤 이동할 칸을 클릭하면 됩니다.
- 내 색(백/흑)과 AI 난이도(쉬움/보통/어려움)를 고를 수 있고, 무르기와 기보 보기를 지원합니다.
- 웹 버전은 [Pyodide](https://pyodide.org)로 이 저장소의 `engine.py`, `ai.py`를 브라우저에서 그대로 실행합니다. 그래서 규칙과 AI가 CLI 버전과 똑같습니다.
- 첫 접속 때는 Python 런타임을 내려받느라 10초 정도 걸릴 수 있습니다.

## 요구 사항

- Python 3.10 이상
- 외부 패키지 없음

## 실행 방법

```bash
git clone https://github.com/Dowon-Kang/chess.git
cd chess
python play.py
```

### 옵션

| 명령 | 설명 |
|---|---|
| `python play.py` | 백(White)으로 AI와 대국 |
| `python play.py --color b` | 흑(Black)으로 AI와 대국 |
| `python play.py --ai-vs-ai` | AI끼리 대국하는 것을 관전 |
| `python play.py --depth 2` | AI 탐색 깊이 지정 (기본값 3) |
| `python play.py --ai-vs-ai --max-moves 200` | AI 대국의 최대 반수(ply) 제한 (기본값 300) |

## 조작법

| 입력 | 동작 |
|---|---|
| `e2e4`, `e7e8q` | UCI 표기로 수 두기 (프로모션은 끝에 기물 문자) |
| `e4`, `Nf3`, `Bxc6`, `e8=Q` | SAN 표기로 수 두기 |
| `O-O`, `O-O-O` | 킹사이드 / 퀸사이드 캐슬링 |
| `moves` | 현재 가능한 모든 합법 수 보기 |
| `undo` | 내 수와 AI 수를 함께 무르기 |
| `quit` | 게임 종료 |

보드는 대문자가 백, 소문자가 흑입니다 (`K` 킹, `Q` 퀸, `R` 룩, `B` 비숍, `N` 나이트, `P` 폰).

```
8 r n b q k b n r
7 p p p p p p p p
6 . . . . . . . .
5 . . . . . . . .
4 . . . . P . . .
3 . . . . . . . .
2 P P P P . P P P
1 R N B Q K B N R
  a b c d e f g h
```

## 프로젝트 구조

```
chess/
├── engine.py       # 보드, 합법 수 생성, 게임 종료 판정
├── ai.py           # alpha-beta minimax AI
├── play.py         # CLI 대국 프로그램
├── index.html      # 웹 버전 UI
├── worker.js       # 웹 버전: Pyodide로 엔진·AI를 실행하는 Web Worker
└── INTERFACE.md    # 엔진과 AI 사이의 API 명세
```

### engine.py

- 보드는 64칸 리스트로 표현합니다 (`a1 = 0`, `h8 = 63`).
- 의사 합법 수(pseudo-legal moves)를 만든 뒤, 둔 후에 자기 킹이 공격받는 수를 걸러 합법 수를 구합니다.
- `push()` / `pop()`으로 수를 두고 무를 수 있어 탐색에 그대로 쓸 수 있습니다.
- FEN 문자열로 임의의 포지션을 불러올 수 있습니다.

### ai.py

- **탐색**: negamax 형태의 minimax + alpha-beta 가지치기
- **평가**: 기물 가치 + 기물 위치 점수(piece-square table)
- **수 정렬**: 잡는 수와 프로모션을 먼저 탐색해 가지치기 효율 향상
- **메이트 점수**: 더 빠른 메이트를 선호하도록 깊이를 반영

## API 사용 예시

```python
from engine import Board
from ai import choose_move

board = Board()
board.push(board.parse_move("e4"))

move = choose_move(board, depth=3)
print(move)                  # 예: e7e5
board.push(move)

print(board)
print(board.is_game_over(), board.outcome_text())
```

자세한 API는 [INTERFACE.md](INTERFACE.md)를 참고하세요.

## 검증

수 생성의 정확성은 perft(주어진 깊이까지 가능한 모든 수의 개수)로 확인했습니다.

| 포지션 | 깊이 | 결과 | 기준값 |
|---|---|---|---|
| 시작 포지션 | 4 | 197,281 | 197,281 ✅ |
| Kiwipete | 3 | 97,862 | 97,862 ✅ |
| Position 3 (앙파상·핀) | 4 | 43,238 | 43,238 ✅ |

```bash
python -c "from engine import Board, perft; print(perft(Board(), 4))"   # 197281
python ai.py                                                             # AI 자체 테스트
```

## 성능

| 깊이 | 수당 소요 시간 (대략) |
|---|---|
| 2 | 0.1초 미만 |
| 3 | 약 1초 |

## 한계와 개선 방향

- 깊이 3에서는 엔드게임을 마무리하지 못하고 반복하는 경우가 있습니다.
- 개선 아이디어: quiescence search, iterative deepening, transposition table, 오프닝 북

## 만든 방법

엔진(`engine.py`)과 CLI(`play.py`)는 Claude Code가, AI(`ai.py`)는 Codex가 [INTERFACE.md](INTERFACE.md)에 정한 API를 기준으로 각각 작성한 뒤 하나로 합쳤습니다.
