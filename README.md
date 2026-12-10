# shift-roster (우리 가게 근무표)

Be My Agent 2026 공모전 작품의 MCP Server.
직원, 근무 시간대, 기간, 조건을 받아 조건을 지키는 근무표와 조건 점검표를 고정 틀의 한국어 Markdown 보고서로 돌려준다.

## 도구

`make_roster(staff, shifts, period_start?, period_end?, rules?, other_requests?) -> str`

- 같은 입력에는 항상 같은 글자를 돌려준다. 모델, 난수를 쓰지 않는다.
- 풀이는 OR-Tools CP-SAT. 지원하지 않는 조건은 「반영하지 못한 조건」에 그대로 적는다.

## 조건 종류 10개

| kind | 뜻 |
| --- | --- |
| unavailable | 그 요일·날짜(·근무)에 넣지 않는다 |
| only_shift | 그 근무에만 넣는다 |
| max_days_week | 한 주(월-일) 근무일 상한 |
| max_hours_week | 한 주(월-일) 근무 시간 상한 |
| max_consecutive | 연속 근무일 상한 |
| no_sequence | 앞 근무 다음 날에 뒤 근무를 넣지 않는다 |
| apart | 두 사람을 같은 날 같은 근무에 넣지 않는다 |
| needs_partner | 함께 있어야 할 사람이 있다 |
| need | 그 요일·날짜의 필요 인원을 바꾼다 |
| fixed | 그 칸에 반드시 넣으려고 한다 |

## 실행

1. 의존성을 설치한다: `uv sync`
2. 서버를 띄운다 (`/mcp`, `/`, `/health`, 포트 8000): `uv run python -m shift_roster.server`
3. 다른 창에서 연결을 확인한다: `scripts/smoke.sh http://localhost:8000/mcp`. 같은 결과가 두 번 나오면 `SAME` 을 쓴다.
4. 시험을 돌린다: `uv run pytest`
5. 시나리오 6개의 기준 결과를 쓴다 (저장소 맨 위에서): `PYTHONPATH=src python scripts/make_golden.py --out scenarios/golden`

## 라이선스

- OR-Tools: Apache License 2.0
- MCP Python SDK: MIT
