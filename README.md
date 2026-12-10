# shift-roster (우리 가게 근무표)

Be My Agent 2026 공모전 작품의 MCP Server.
직원, 근무 시간대, 조건을 받아 조건을 지키는 근무표와 조건 점검표를 고정 틀의 한국어 보고서로 돌려준다.

## 도구

`make_roster(staff, shifts, period_start?, period_end?, rules?, other_requests?) -> str`

- 같은 입력에는 항상 같은 글자를 돌려준다. 모델, 시각, 난수를 쓰지 않는다.
- 풀이는 OR-Tools CP-SAT. 지원하지 않는 조건은 「반영하지 못한 조건」에 그대로 적는다.

## 실행

```bash
uv sync
uv run pytest
```

서버(`/mcp`, `/health`)는 Task 2에서 추가한다.
