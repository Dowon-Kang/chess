# ♟️ Chess

순수 Python으로 만든 터미널 체스 게임입니다. 외부 라이브러리 없이 체스 규칙 전체를 구현했고, alpha-beta minimax AI와 대국할 수 있습니다.

## 특징

- **완전한 규칙 구현**: 캐슬링, 앙파상, 프로모션, 체크·체크메이트
- **무승부 판정**: 스테일메이트, 50수 규칙, 3회 동형 반복, 기물 부족
- **perft 검증**: 표준 테스트 포지션의 수 생성 결과가 공개된 기준값과 일치
- **AI 상대**: alpha-beta minimax + quiescence search, 탐색 깊이·시간 제한 조절 가능
- **편한 입력**: UCI 표기(`e2e4`)와 SAN 표기(`Nf3`, `O-O`) 모두 지원
- **기보 저장**: SAN 기보, FEN·PGN 출력

## 🌐 브라우저에서 바로 플레이

설치 없이 아래 링크에서 바로 플레이할 수 있습니다.

**👉 https://dowon-kang.github.io/chess/**

- 기물을 클릭하거나 끌어서(드래그 앤 드롭, 터치 지원) 옮기면 됩니다.
- 내 색(백/흑)과 AI 난이도(쉬움 0.3초/보통 1초/어려움 3초, 수당 생각 시간 기준)를 고를 수 있습니다.
- 기보의 수를 클릭하거나 ⏮◀▶⏭ 버튼, Home/←/→/End 키로 지난 국면을 다시 볼 수 있습니다.
- SAN 기보, 잡은 기물과 점수 차, 무르기, 보드 뒤집기(⇅), 프로모션 기물 선택을 지원합니다.
- **PGN 복사**·**FEN 복사** 버튼으로 기보와 포지션을 저장할 수 있습니다.
- 주소 뒤에 `?fen=<FEN>`을 붙이면 그 포지션에서 시작합니다. 예: [백랭크 메이트 문제](https://dowon-kang.github.io/chess/?fen=6k1/5ppp/8/8/8/8/5PPP/3R2K1%20w%20-%20-%200%201)
- 웹 버전은 [Pyodide](https://pyodide.org)로 이 저장소의 `engine.py`, `ai.py`를 브라우저에서 그대로 실행합니다. 그래서 규칙과 AI가 CLI 버전과 똑같습니다.
- 첫 접속 때는 Python 런타임을 내려받느라 10초 정도 걸릴 수 있습니다.
- 진행 중인 대국은 자동 저장되어 새로고침해도 이어서 둘 수 있고, **힌트** 버튼으로 추천 수를 볼 수 있습니다.
- 키보드(방향키·Enter)와 스크린리더로도 둘 수 있고, OS 설정에 따라 라이트/다크 테마가 바뀝니다.

### 🎓 체스 배우기

- **레슨 15개**: 기물 이동법, 기본 체크메이트(킹+퀸, 킹+룩), 전술(포크·핀·스큐어·디스커버드 어택·백랭크 메이트)
- **퍼즐**: 엔진으로 정답을 검증한 퍼즐. 같은 수준으로 이기는 다른 수도 정답 처리합니다.
- **학습 모드**: 내가 둔 수마다 최선/좋음/부정확/실수/블런더를 판정하고, 더 나은 수와 이유(기물을 공짜로 줌, 메이트를 놓침 등)를 보여줍니다.
- **복기**: 대국 후 평가 그래프와 실수 목록을 보고, 누르면 그 국면으로 이동합니다.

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
| `python play.py --depth 6 --time 3` | 수당 최대 3초, 시간 안에서 최대 깊이 6까지 탐색 |
| `python play.py --fen "<FEN>"` | 지정한 포지션에서 시작 |
| `python play.py --ai-vs-ai --max-moves 200` | AI 대국의 최대 반수(ply) 제한 (기본값 300) |

## 조작법

| 입력 | 동작 |
|---|---|
| `e2e4`, `e7e8q` | UCI 표기로 수 두기 (프로모션은 끝에 기물 문자) |
| `e4`, `Nf3`, `Bxc6`, `e8=Q` | SAN 표기로 수 두기 |
| `O-O`, `O-O-O` | 킹사이드 / 퀸사이드 캐슬링 |
| `moves` | 현재 가능한 모든 합법 수 보기 (SAN) |
| `history` | 지금까지의 기보 보기 |
| `fen` | 현재 포지션을 FEN으로 출력 |
| `pgn` | 지금까지의 대국을 PGN으로 출력 (게임이 끝나면 자동 출력) |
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
- FEN 문자열로 임의의 포지션을 불러오고(`Board(fen)`), 내보낼 수 있습니다(`board.fen()`).
- `board.san(move)`로 수를 SAN 표기(`Nbd7`, `exd5`, `e8=Q+`, `O-O`, `Qg7#`)로 바꿉니다.

### ai.py

- **탐색**: negamax 형태의 minimax + alpha-beta 가지치기
- **평가**: 기물 가치 + 기물 위치 점수, 폰 구조(겹폰·고립폰·패스폰), 킹 안전, 비숍 페어, 엔드게임 킹 위치
- **quiescence search**: 탐색 끝에서 잡는 수를 최대 4수 더 살펴 수평선 효과를 줄임
- **수 정렬**: MVV-LVA(가치 높은 기물을 싼 기물로 잡는 수 우선), 프로모션, 킬러 무브
- **iterative deepening**: `time_limit`을 주면 깊이 1부터 늘려가며 시간 안에 끝난 최선수를 반환
- **메이트 점수**: 더 빠른 메이트를 선호하도록 깊이를 반영
- **transposition table**: Zobrist 해시로 이미 본 국면 재사용
- **late move reduction**: 뒤쪽 조용한 수는 얕게 탐색
- **오프닝 북**: 흔한 오프닝 몇 수를 무작위로 골라 대국마다 다른 초반
- **학습자 레벨**: `skill` 1~10. 낮을수록 얕게 읽고 사람처럼 가끔 실수합니다(4 이상은 1수 메이트를 놓치지 않음).
- **수 분석**: `evaluate_position(board)`(백 기준 센티폰), `analyze_move(board, move)`(판정, 최선수, 이유 태그)

## API 사용 예시

```python
from engine import Board
from ai import choose_move

board = Board()
board.push(board.parse_move("e4"))

move = choose_move(board, depth=6, time_limit=2.0)   # 최대 2초
print(board.san(move))       # 예: Nc6
board.push(move)
print(board.fen())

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
python engine.py                                                         # SAN·FEN 자체 테스트
python ai.py                                                             # AI 자체 테스트
```

AI 강화 단계별 맞대결(랜덤 2수 오프닝, 색 교대, 직전 버전 대비):

| 단계 | 조건 | 결과 |
|---|---|---|
| 전술 탐색(quiescence, 수 정렬) | 깊이 2, 10판 | 95% (최초 버전 대비) |
| TT, 평가 튜닝, LMR | 깊이 2, 20판 | 68% |
| 탐색 속도 1.63배, 오프닝 북 | 수당 0.3초, 20판 | 75% |
| 잡는 수 직접 생성 | 수당 0.3초, 20판 | 68% |

## 한계와 개선 방향

- 순수 Python이라 초당 탐색 노드 수가 C 엔진보다 훨씬 적습니다.
- 엔드게임 테이블베이스가 없어 복잡한 엔드게임은 약합니다.

## 만든 방법

Herdr로 두 에이전트가 역할을 나눠 작업했습니다. 규칙은 [CLAUDE.md](CLAUDE.md)에 있습니다.

- **Claude Code 총괄 리더**: 설계, 과제 배분, 벤치마크·perft 검증, `main` 병합과 배포
- **Claude Code UI 팀장**: 웹 UI, 접근성, 학습 시스템(레슨·퍼즐·학습 모드·복기)
- **Codex**: AI 구현과 강화, 엔진의 SAN·FEN 기능, 수 분석 API
- 에이전트마다 별도 브랜치와 git worktree(`feature/ai`, `feature/ui`)에서 작업하고, 총괄 리더가 검증 후 병합합니다.
- 모든 작업은 작성하지 않은 쪽이 리뷰하고, 모듈 간 약속은 [INTERFACE.md](INTERFACE.md)에 정했습니다.
