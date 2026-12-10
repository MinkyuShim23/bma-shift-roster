import copy
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scenarios.scenarios import SCENARIOS
from shift_roster.core import make_roster_text
from shift_roster.model import MAX_REPORT
from shift_roster.normalize import normalize
from shift_roster.solve import solve

TODAY = date(2026, 12, 10)
BAD_ARGS = [
    {},
    {"staff": 5, "shifts": "x"},
    {"staff": ["a", "b"], "shifts": [{"need": 1}]},
    {"staff": ["a", "b"], "shifts": [{"name": "오픈", "need": 1}], "rules": None},
    {"staff": ["a", "b"], "shifts": [{"name": "오픈", "need": 10**400}]},
    {"staff": ["a", "b"], "shifts": [{"name": "오픈", "need": 1}],
     "rules": [{"kind": "max_days_week", "who": ["전원"], "value": 10**400}]},
    {"staff": ["a", "b"], "shifts": [{"name": " ", "need": 1}]},
]


@pytest.mark.parametrize("i", range(6))
def test_scenarios_have_expected_shape(i):
    out = make_roster_text(SCENARIOS[i]["args"], TODAY)
    assert len(out) <= MAX_REPORT
    want = [("근무 칸 21개 중 21개", "조건 3개 중 3개"),
            ("근무 칸 21개 중 15개", "(1명 부족)", "조건 2개 중 2개"),
            ("- 「지난주 주말에 일한 사람은 이번 주말에 빼 줘」: 이 도구가 다루지 않는 조건입니다",
             "- 「공휴일은 주말처럼 해 줘」: 이 도구가 다루지 않는 조건입니다", "근무 칸 21개 중 21개", "한 주(월-일) 15시간 미만"),
            ("근무 칸 23개 중 23개", "| 다솜: 토 오후 고정 | 지킴 |", "| 마루: 가은·라희 중 1명과 함께 | 지킴 |", "조건 6개 중 6개"),
            ("근무 칸 155개 중 155개", "기호: 데=데이, 이=이브닝, 나=나이트, －=쉼", "조건 7개 중 7개", "이브닝 다음 날 데이 없음"),
            ("# 우리 가게 근무표 사용법", "예시:")][i]
    assert all(w in out for w in want), out
    assert "~" not in out


def test_same_text_three_times():
    for s in SCENARIOS:
        assert len({make_roster_text(s["args"], TODAY) for _ in range(3)}) == 1


@pytest.mark.parametrize("args", BAD_ARGS)
def test_bad_args_never_raise(args):
    assert make_roster_text(args, TODAY).startswith("# ")


def test_error_inside_flow_becomes_notice(monkeypatch):
    import shift_roster.core as core

    def boom(problem):
        raise RuntimeError("x")

    monkeypatch.setattr(core, "solve", boom)
    out = make_roster_text(SCENARIOS[0]["args"], TODAY)
    assert out.startswith("# 근무표를 만들지 못했습니다") and "입력" in out


def test_whole_period_shift_ban_keeps_person_off_that_shift():
    args = copy.deepcopy(SCENARIOS[0]["args"])
    args["rules"].append({"kind": "unavailable", "who": ["서준"], "shift": ["오픈"]})
    assert "| 서준: 오픈 근무 불가 | 지킴 |" in make_roster_text(args, TODAY)
    roster = solve(normalize(args, TODAY))
    assert all("서준" not in names for (_, s), names in roster.items() if s == "오픈")
