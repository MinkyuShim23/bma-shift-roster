import asyncio

from shift_roster.server import mcp

STAFF = ["민수", "지영"]
OPEN = {"name": "오픈", "start": "07:00", "end": "15:00", "need": 1}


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
