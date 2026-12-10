import asyncio
import time

import pytest

import shift_roster.server as server
from shift_roster.core import ERROR_LINE
from shift_roster.server import mcp

STAFF = ["민수", "지영"]
OPEN = {"name": "오픈", "start": "07:00", "end": "15:00", "need": 1}


@pytest.fixture(autouse=True)
def empty_cache():
    server._cache.clear()
    yield
    server._cache.clear()


def call(args: dict) -> str:
    result = asyncio.run(mcp.call_tool("make_roster", args))
    content = result[0] if isinstance(result, tuple) else result
    return content[0].text


def test_missing_need_means_one_person():
    out = call({"staff": STAFF, "shifts": [{"name": "오픈", "start": "07:00", "end": "15:00"}],
                "period_start": "2026-12-14", "period_end": "2026-12-20"})
    assert out.startswith("# 근무표: 2026-12-14(월)부터") and "근무 칸 7개 중 7개" in out


def test_null_lists_and_single_strings_are_read():
    out = call({"staff": STAFF, "shifts": [OPEN], "period_start": "2026-12-14", "period_end": "2026-12-20",
                "rules": None, "other_requests": None})
    assert out.startswith("# 근무표: ") and "조건은 없습니다." in out
    out = call({"staff": STAFF, "shifts": [OPEN], "period_start": "2026-12-14", "period_end": "2026-12-20",
                "rules": [{"kind": "unavailable", "who": "민수", "weekdays": "화", "dates": None}]})
    assert "| 민수: 화 근무 불가 | 지킴 |" in out


def test_value_that_is_not_a_number_is_dropped_by_normalize():
    out = call({"staff": STAFF, "shifts": [OPEN], "period_start": "2026-12-14", "period_end": "2026-12-20",
                "rules": [{"kind": "max_days_week", "who": ["전원"], "value": "5일"}]})
    assert "- 「주 근무일 상한: 전원」: 0 이상의 정수가 필요합니다" in out


def test_invalid_args_give_korean_error_text():
    out = call({"staff": STAFF, "shifts": [{"start": "07:00", "need": 1}]})
    assert out.startswith("# 근무표를 만들지 못했습니다\n\n입력을 처리하지 못했습니다.")


def test_schema_mentions_need_default_and_no_sequence_who():
    tool = asyncio.run(mcp.list_tools())[0]
    need = tool.inputSchema["$defs"]["ShiftArg"]["properties"]["need"]
    assert need["default"] == 1 and "사용자가 인원을 적지 않았으면 1" in need["description"]
    assert "ShiftArg" in str(tool.inputSchema["properties"]["shifts"])
    line = next(x for x in tool.description.split("\n") if "no_sequence:" in x)
    assert "who 는 쓰지 않는다. 모든 직원에게 적용한다" in line

def test_numeric_strings_are_read_as_numbers():
    out = call({"staff": STAFF, "shifts": [{"name": "오픈", "start": "07:00", "end": "15:00", "need": "1"}],
                "period_start": "2026-12-14", "period_end": "2026-12-20",
                "rules": [{"kind": "max_days_week", "who": ["전원"], "value": "4"},
                          {"kind": "need", "weekdays": ["화"], "value": "0"},
                          {"kind": "max_consecutive", "value": "2.5"}]})
    assert "| 모두: 한 주(월-일) 4일까지 | 지킴 |" in out and "| 화: 0명 | 지킴 |" in out
    assert "| 12/15(화) | - |" in out
    assert "- 「연속 근무 상한」: 0 이상의 정수가 필요합니다" in out


# ---- 동시 호출과 결과 기억 ----

def _fake(monkeypatch, delay=0.0, text="# 근무표: 가짜"):
    calls = []

    def fake(args, today=None):
        calls.append(args["staff"])
        time.sleep(delay)
        return text

    monkeypatch.setattr(server, "make_roster_text", fake)
    return calls


def _args(*staff):
    return {"staff": list(staff), "shifts": [OPEN]}


async def _call_async(args):
    result = await mcp.call_tool("make_roster", args)
    content = result[0] if isinstance(result, tuple) else result
    return content[0].text


def test_other_requests_are_answered_while_solving(monkeypatch):
    _fake(monkeypatch, delay=0.5)

    async def main():
        started = time.perf_counter()

        async def lister():
            await asyncio.sleep(0.05)
            await mcp.list_tools()
            return time.perf_counter() - started - 0.05

        _, waited = await asyncio.gather(_call_async(_args("민수", "지영")), lister())
        return waited

    assert asyncio.run(main()) < 0.2


def test_same_args_are_solved_once(monkeypatch):
    calls = _fake(monkeypatch)
    assert call(_args("민수", "지영")) == call(_args("민수", "지영")) == "# 근무표: 가짜"
    assert len(calls) == 1
    call(_args("민수", "서준"))
    assert len(calls) == 2


def test_same_args_at_the_same_time_are_solved_once(monkeypatch):
    calls = _fake(monkeypatch, delay=0.3)

    async def main():
        return await asyncio.gather(_call_async(_args("민수", "지영")), _call_async(_args("민수", "지영")))

    assert asyncio.run(main()) == ["# 근무표: 가짜", "# 근무표: 가짜"]
    assert len(calls) == 1


def test_error_text_is_not_kept(monkeypatch):
    calls = _fake(monkeypatch, text=f"# 근무표를 만들지 못했습니다\n\n{ERROR_LINE}")
    call(_args("민수", "지영"))
    call(_args("민수", "지영"))
    assert len(calls) == 2


def test_oldest_text_is_dropped_over_the_limit(monkeypatch):
    calls = _fake(monkeypatch)
    monkeypatch.setattr(server, "CACHE_MAX", 2)
    for staff in (("가", "나"), ("가", "다"), ("가", "라")):
        call(_args(*staff))
    call(_args("가", "라"))
    assert len(calls) == 3
    call(_args("가", "나"))
    assert len(calls) == 4


def test_unavailable_line_explains_whole_period_shift():
    tool = asyncio.run(mcp.list_tools())[0]
    line = next(x for x in tool.description.split("\n") if "unavailable:" in x)
    assert line.strip() == ("- unavailable: who, weekdays 또는 dates, shift(선택). 그 요일·날짜(·근무)에 넣지 않는다. "
                            "휴무 신청도 이것이다. 기간 내내 어떤 근무를 못 하면 shift 만 넣고 weekdays 와 dates 는 비운다.")
