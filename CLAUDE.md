# CLAUDE.md

## 프로젝트 개요
- 순수 Python 체스 (외부 패키지 없음, Python 3.10+)
- `engine.py`: 규칙·수 생성 / `ai.py`: alpha-beta minimax / `play.py`: CLI
- `index.html` + `worker.js`: Pyodide 웹 버전 (GitHub Pages). `engine.py`, `ai.py`를 그대로 불러 씀
- `INTERFACE.md`: 모듈 간 인터페이스 약속. 공개 API를 바꾸면 이 문서도 함께 고칠 것

## 팀 운영 규칙 (Herdr)
- Claude는 리더: 설계, 작업 분배, 최종 통합과 커밋
- Codex 패널은 구현 담당: 기능 단위로 맡김
- 작업이 끝나면 반드시 작성하지 않은 다른 에이전트가 리뷰
- 동시에 같은 파일을 고치지 않는다. 기본 담당:
  - 엔진·AI (`engine.py`, `ai.py`) / 인터페이스 (`play.py`, `index.html`, `worker.js`) 중 하나씩 나눠 맡김
- 병렬 작업 시 에이전트마다 별도 브랜치 사용 (예: `feature/ai`), 통합은 리더가 `main`에 병합
- 에이전트는 처음엔 2개까지만 운용

## 검증
- `engine.py` 수정 후에는 perft 기준값이 그대로인지 확인
- 웹 버전에 영향이 있는 변경은 브라우저에서 한 판 두어 확인
- `worker.js`를 바꾸면 `index.html`의 `WORKER_VERSION`도 올릴 것 (브라우저 캐시에 남은 예전 워커 방지). `engine.py`, `ai.py`는 `no-cache`로 불러오므로 해당 없음
