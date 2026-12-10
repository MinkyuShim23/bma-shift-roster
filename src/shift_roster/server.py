"""우리 가게 근무표 MCP Server (Streamable HTTP)."""
import datetime
import json
import os
import threading
from typing import Annotated, Any
from zoneinfo import ZoneInfo

import anyio
import uvicorn
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import BaseModel, BeforeValidator, Field, WithJsonSchema
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from shift_roster.core import ERROR_LINE, make_roster_text
from shift_roster.model import Notice
from shift_roster.report import render_notice


class RosterMCP(FastMCP):
    """인자 검증이 실패해도 영어 오류 대신 한국어 오류 안내문을 돌려준다."""

    async def call_tool(self, name: str, arguments: dict[str, Any]):
        try:
            return await super().call_tool(name, arguments)
        except ToolError:
            tool = self._tool_manager.get_tool(name)
            if tool is None:
                raise
            return tool.fn_metadata.convert_result(render_notice(Notice("error", (ERROR_LINE,))))


mcp = RosterMCP(
    "shift-roster",
    instructions="직원, 근무 시간대, 기간, 조건으로 근무표와 조건 점검표를 만든다. 결과는 완성된 한국어 Markdown 글이다.",
    host="0.0.0.0",
    port=int(os.environ.get("PORT", "8000")),
    stateless_http=True,
    json_response=True,
)


def _as_list(v):
    """목록 자리의 None 은 빈 목록, 문자열 하나는 그 문자열 1개의 목록."""
    if v is None:
        return []
    return [v] if isinstance(v, str) else v


StrList = Annotated[list[str], BeforeValidator(_as_list)]


def _as_number(v):
    """숫자로 읽히는 글은 숫자로 (정수이면 int). 그 밖의 값은 그대로."""
    if not isinstance(v, str):
        return v
    try:
        f = float(v)
    except ValueError:
        return v
    return int(f) if f.is_integer() else f


# 숫자가 아닌 값도 그대로 넘겨 정리 단계가 「반영하지 못한 조건」으로 적는다. 스키마는 숫자로 둔다
Number = Annotated[Any, BeforeValidator(_as_number), WithJsonSchema({"anyOf": [{"type": "number"}, {"type": "null"}]})]


class ShiftArg(BaseModel):
    name: str = Field(description="근무 이름. 사용자가 쓴 글자 그대로. 예: 오픈, 마감, 나이트")
    start: str | None = Field(default=None, description="시작 시각 HH:MM. 예: 07:00. 사용자가 적지 않았으면 비운다")
    end: str | None = Field(default=None, description="끝 시각 HH:MM. 예: 15:00. 사용자가 적지 않았으면 비운다")
    need: Annotated[int, BeforeValidator(_as_number)] = Field(
        default=1, description="한 칸에 필요한 인원. 예: 2. 사용자가 인원을 적지 않았으면 1")


class RuleArg(BaseModel):
    kind: str = Field(description="조건 종류. 도구 설명의 10개 가운데 하나")
    who: StrList = Field(default_factory=list, description="대상 직원 이름. 모두에게 적용하면 [\"전원\"]")
    shift: StrList = Field(default_factory=list, description="근무 이름 목록. no_sequence 는 [앞 근무, 뒤 근무]")
    weekdays: StrList = Field(default_factory=list, description="요일 목록. 월 화 수 목 금 토 일 중에서")
    dates: StrList = Field(default_factory=list, description="날짜 목록. YYYY-MM-DD 또는 MM-DD")
    value: Number = Field(default=None, description="숫자 값. 일수, 시간, 인원 등")
    strict: bool = Field(default=False, description="max_hours_week 에서 「미만」이면 true. 「이하」이면 false")
    partners: StrList = Field(default_factory=list, description="needs_partner 에서 함께 있어야 할 직원 이름")


CACHE_MAX = 256
_cache: dict[str, str] = {}  # 오늘 날짜 + 인자 -> 보고서 글. 넣은 순서로 오래된 것을 뺀다
_solve_lock = threading.Lock()  # 서버는 1 vCPU 다. 풀이는 한 번에 하나만 돈다


def _roster_text_cached(args: dict) -> str:
    """작업 스레드에서 부른다. 같은 날 같은 인자의 글은 기억해 두고 다시 풀지 않는다."""
    today = datetime.datetime.now(ZoneInfo("Asia/Seoul")).date()
    key = today.isoformat() + json.dumps(args, ensure_ascii=False, sort_keys=True)
    hit = _cache.get(key)
    if hit is not None:
        return hit
    with _solve_lock:
        hit = _cache.get(key)
        if hit is not None:
            return hit
        text = make_roster_text(args, today)
        if ERROR_LINE not in text:
            _cache[key] = text
            while len(_cache) > CACHE_MAX:
                del _cache[next(iter(_cache))]
        return text


@mcp.tool()
async def make_roster(
    staff: StrList = Field(description="직원 이름 목록. 사용자가 쓴 글자 그대로. 없으면 빈 목록"),
    shifts: Annotated[list[ShiftArg], BeforeValidator(_as_list)] = Field(description="근무 시간대 목록. 없으면 빈 목록"),
    period_start: str | None = Field(default=None, description="기간 시작 날짜. YYYY-MM-DD 또는 MM-DD. 날짜가 아니면 비운다"),
    period_end: str | None = Field(default=None, description="기간 끝 날짜. YYYY-MM-DD 또는 MM-DD. 날짜가 아니면 비운다"),
    rules: Annotated[list[RuleArg], BeforeValidator(_as_list)] = Field(
        default_factory=list, description="조건 목록. 아래 10개 종류만"),
    other_requests: StrList = Field(default_factory=list, description="10개 종류에 맞지 않는 조건의 원문. 글자 그대로"),
) -> str:
    """직원, 근무 시간대, 조건으로 근무표와 조건 점검표를 만든다.

    돌려주는 값은 완성된 한국어 Markdown 글이다. 글자 그대로 사용자에게 보여 준다.
    날짜는 YYYY-MM-DD 또는 MM-DD. 요일은 월 화 수 목 금 토 일. who 는 ["전원"] 도 된다.
    직원과 근무 시간대가 없으면 staff 와 shifts 를 빈 목록으로 부른다. 그러면 사용법 안내문을 돌려준다.
    아래 10개 종류에 뜻이 정확히 맞지 않는 조건은 rules 에 넣지 않고 other_requests 에 원문 그대로 넣는다.

    조건 종류 (kind: 쓰는 인자, 뜻):
    - unavailable: who, weekdays 또는 dates, shift(선택). 그 요일·날짜(·근무)에 넣지 않는다. 휴무 신청도 이것이다. 기간 내내 어떤 근무를 못 하면 shift 만 넣고 weekdays 와 dates 는 비운다.
    - only_shift: who, shift(1개 이상). 그 근무에만 넣는다.
    - max_days_week: who 또는 전원, value. 한 주(월~일) 근무일 상한.
    - max_hours_week: who 또는 전원, value. 한 주 근무 시간 상한. 「미만」이면 strict 를 true 로 한다.
    - max_consecutive: value, shift(선택), who(선택). 연속 근무일 상한. shift 가 있으면 그 근무의 연속 상한.
    - no_sequence: shift 2개 [앞, 뒤]. 앞 근무를 한 다음 날에 뒤 근무를 넣지 않는다. who 는 쓰지 않는다. 모든 직원에게 적용한다.
    - apart: who 2명. 두 사람을 같은 날 같은 근무에 넣지 않는다.
    - needs_partner: who, partners(1명 이상). who 가 들어간 근무에는 partners 중 1명 이상이 함께 있다.
    - need: value, shift(선택), weekdays 또는 dates. 그 요일·날짜의 필요 인원을 바꾼다. 0 이면 그 근무는 없다.
    - fixed: who, shift, weekdays 또는 dates. 그 칸에 반드시 넣으려고 한다.
    """
    args = {
        "staff": staff,
        "shifts": [s.model_dump() for s in shifts],
        "period_start": period_start,
        "period_end": period_end,
        "rules": [r.model_dump() for r in rules],
        "other_requests": other_requests,
    }
    return await anyio.to_thread.run_sync(_roster_text_cached, args)


@mcp.custom_route("/health", methods=["GET"])
async def health(request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


def build_app():
    """MCP 요청을 /mcp 와 / 두 경로에서 받는다. 프록시가 어느 경로로 넘겨도 동작한다."""
    app = mcp.streamable_http_app()
    endpoint = next(r.endpoint for r in app.routes if getattr(r, "path", None) == "/mcp")
    app.router.routes.append(Route("/", endpoint=endpoint))
    return app


def main() -> None:
    uvicorn.run(build_app(), host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))


if __name__ == "__main__":
    main()
