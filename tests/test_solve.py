import copy
import datetime
import hashlib
import random
import subprocess
import sys
import time
from pathlib import Path

import pytest

from scenarios.scenarios import SCENARIOS
from shift_roster import solve as solve_module
from shift_roster.check import check, hard_violations, shortages
from shift_roster.model import WEEKDAYS, Problem
from shift_roster.normalize import KINDS, normalize
from shift_roster.solve import solve

TODAY = datetime.date(2026, 12, 10)
ROOT = Path(__file__).resolve().parent.parent


def _problem(args: dict) -> Problem:
    p = normalize(args, TODAY)
    assert isinstance(p, Problem)
    return p


def _rule(kind, who=(), shift=(), weekdays=(), dates=(), value=None, strict=False, partners=()):
    return {
        "kind": kind, "who": list(who), "shift": list(shift), "weekdays": list(weekdays),
        "dates": list(dates), "value": value, "strict": strict, "partners": list(partners),
    }


def random_problem(rng: random.Random) -> Problem:
    while True:
        staff = [f"직원{i + 1}" for i in range(rng.randint(2, 6))]
        n_days = rng.randint(1, 10)
        start = datetime.date(2026, 12, 14)
        end = start + datetime.timedelta(n_days - 1)
        shifts = []
        for i in range(rng.randint(1, 3)):
            h = rng.randint(0, 23)
            shifts.append({
                "name": f"근무{i + 1}", "start": f"{h:02d}:00",
                "end": f"{(h + rng.randint(3, 10)) % 24:02d}:00",
                "need": rng.randint(1, min(2, len(staff))),
            })
        names = [s["name"] for s in shifts]

        def some(pool, lo=1, hi=2):
            return rng.sample(pool, rng.randint(lo, min(hi, len(pool))))

        def days():
            if rng.random() < 0.5:
                return {"weekdays": some(WEEKDAYS, 1, 3)}
            ds = [start + datetime.timedelta(rng.randrange(n_days)) for _ in range(rng.randint(1, 2))]
            return {"dates": [d.isoformat() for d in ds]}

        rules = []
        for _ in range(rng.randint(0, 8)):
            kind = rng.choice(KINDS)
            if kind == "unavailable":
                r = _rule(kind, who=some(staff, 1, 1), shift=some(names, 0, 1), **days())
            elif kind == "only_shift":
                r = _rule(kind, who=some(staff, 1, 1), shift=some(names))
            elif kind == "max_days_week":
                r = _rule(kind, who=rng.choice([[], ["전원"], some(staff)]), value=rng.randint(0, 7))
            elif kind == "max_hours_week":
                r = _rule(kind, who=rng.choice([[], some(staff)]), value=rng.randint(0, 50),
                          strict=rng.random() < 0.5)
            elif kind == "max_consecutive":
                r = _rule(kind, who=rng.choice([[], some(staff, 1, 1)]), shift=some(names, 0, 1),
                          value=rng.randint(0, 5))
            elif kind == "no_sequence":
                r = _rule(kind, shift=[rng.choice(names), rng.choice(names)])
            elif kind == "apart":
                r = _rule(kind, who=rng.sample(staff, 2))
            elif kind == "needs_partner":
                r = _rule(kind, who=some(staff, 1, 1), partners=some(staff))
            elif kind == "need":
                r = _rule(kind, shift=some(names, 0, 1), value=rng.randint(0, min(2, len(staff))), **days())
            else:
                r = _rule(kind, who=some(staff, 1, 1), shift=some(names, 1, 1), **days())
            rules.append(r)
        p = normalize({
            "staff": staff, "shifts": shifts, "period_start": start.isoformat(),
            "period_end": end.isoformat(), "rules": rules, "other_requests": [],
        }, TODAY)
        if isinstance(p, Problem):
            return p


def test_fills_everything_and_keeps_hard_rules():
    p = _problem(SCENARIOS[0]["args"])
    r = solve(p)
    assert hard_violations(p, r) == [] and shortages(p, r) == []


def test_shortage_instead_of_failure():
    p = _problem(SCENARIOS[1]["args"])
    r = solve(p)
    assert hard_violations(p, r) == []
    assert sum(s.need - s.got for s in shortages(p, r)) == 6


def test_fixed_is_honored_when_possible():
    p = _problem(SCENARIOS[3]["args"])
    assert "다솜" in solve(p)[(5, "오후")]


def test_conflicting_personal_rules_do_not_fail():
    p = _problem({
        "staff": ["가은", "나래", "다솜", "라희"],
        "shifts": [{"name": "오전", "start": "07:00", "end": "15:00", "need": 1},
                   {"name": "오후", "start": "15:00", "end": "23:00", "need": 2}],
        "period_start": "2026-12-21", "period_end": "2026-12-27",
        "rules": [
            _rule("only_shift", who=["나래"], shift=["오전"]),
            _rule("fixed", who=["나래"], shift=["오후"], weekdays=["토"]),
            _rule("unavailable", who=["라희"], weekdays=WEEKDAYS),
        ],
        "other_requests": [],
    })
    r = solve(p)
    cs = check(p, r)
    assert hard_violations(p, r) == [] and all("라희" not in v for v in r.values())
    assert [c.ok for c in cs if c.text == "나래: 토 오후 고정"] == [False]


def test_need_zero_day():
    p = _problem({
        "staff": ["민수", "지영", "서준"],
        "shifts": [{"name": "오픈", "start": "07:00", "end": "15:00", "need": 1},
                   {"name": "마감", "start": "15:00", "end": "23:00", "need": 1}],
        "period_start": "2026-12-14", "period_end": "2026-12-20",
        "rules": [
            _rule("need", weekdays=["월"], value=0),
            _rule("fixed", who=["민수"], shift=["오픈"], weekdays=["월"]),
        ],
        "other_requests": [],
    })
    r = solve(p)
    assert r[(0, "오픈")] == () and r[(0, "마감")] == ()
    assert set(r) == set(p.need)


def test_never_over_need():
    p = _problem(SCENARIOS[4]["args"])
    r = solve(p)
    assert all(len(v) <= p.need[k] for k, v in r.items())
    assert hard_violations(p, r) == []


def test_same_problem_same_roster():
    p = _problem(SCENARIOS[4]["args"])
    assert solve(p) == solve(p)


def test_random_problems_never_break_hard_rules():
    rng = random.Random(20261210)
    for _ in range(200):
        p = random_problem(rng)
        r = solve(p)
        assert hard_violations(p, r) == []
        assert set(r) == set(p.need)


def _even(staff, days_end, need, rules=()):
    return _problem({
        "staff": staff,
        "shifts": [{"name": "근무", "start": "09:00", "end": "17:00", "need": need}],
        "period_start": "2026-12-14", "period_end": days_end,
        "rules": list(rules), "other_requests": [],
    })


def _counts(p: Problem, r) -> dict[str, int]:
    return {n: sum(n in v for v in r.values()) for n in p.staff}


def _weekend_counts(p: Problem, r) -> dict[str, int]:
    return {n: sum(n in v for (d, _), v in r.items() if p.days[d].weekday >= 5) for n in p.staff}


def _hash(r) -> str:
    return hashlib.sha256(repr(sorted(r.items())).encode()).hexdigest()


def test_workload_is_even():
    p = _even(["민수", "지영", "서준", "하은"], "2026-12-27", 2)
    assert _counts(p, solve(p)) == dict.fromkeys(p.staff, 7)


def test_cap_does_not_break_fairness_for_others():
    p = _even(["민수", "지영", "서준", "하은"], "2026-12-27", 2, [_rule("max_days_week", who=["지영"], value=2)])
    counts = _counts(p, solve(p))
    assert counts["지영"] == 4 and sorted(counts.values()) == [4, 8, 8, 8]


def test_weekends_are_even():
    p = _even(["민수", "지영", "서준", "하은"], "2027-01-10", 1)
    assert set(_weekend_counts(p, solve(p)).values()) == {2}


def test_same_result_twice_and_in_new_process():
    p = _problem(SCENARIOS[4]["args"])
    r = solve(p)
    assert r == solve(p)
    code = (
        "import datetime, hashlib\n"
        "from scenarios.scenarios import SCENARIOS\n"
        "from shift_roster.normalize import normalize\n"
        "from shift_roster.solve import solve\n"
        "r = solve(normalize(SCENARIOS[4]['args'], datetime.date(2026, 12, 10)))\n"
        "print(hashlib.sha256(repr(sorted(r.items())).encode()).hexdigest())\n"
    )
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == _hash(r)


def test_staff_and_rule_order_do_not_matter():
    for i in (0, 3):
        args = copy.deepcopy(SCENARIOS[i]["args"])
        a = solve(_problem(args))
        args["staff"].reverse()
        random.Random(i).shuffle(args["rules"])
        b = solve(_problem(args))
        assert {k: set(v) for k, v in a.items()} == {k: set(v) for k, v in b.items()}


def test_month_size_runs_in_time():
    p = _problem(SCENARIOS[4]["args"])
    t = time.perf_counter()
    r = solve(p)
    assert time.perf_counter() - t < 30 and hard_violations(p, r) == []


@pytest.mark.parametrize("failing_stage", [2, 3])
def test_later_stage_without_solution_falls_back(monkeypatch, failing_stage):
    calls = []
    real = solve_module._solve

    def fake(built, limit):
        calls.append(limit)
        return None if len(calls) == failing_stage else real(built, limit)

    monkeypatch.setattr(solve_module, "_solve", fake)
    p = _problem(SCENARIOS[0]["args"])
    r = solve_module._solve_once(p)
    assert len(calls) == failing_stage
    assert set(r) == set(p.need) and hard_violations(p, r) == []
    assert all(len(v) <= p.need[k] for k, v in r.items())


def test_largest_size_runs_in_time():
    staff = [f"직원{i + 1:02d}" for i in range(12)]
    p = _problem({
        "staff": staff,
        "shifts": [{"name": "A", "start": "06:00", "end": "12:00", "need": 2},
                   {"name": "B", "start": "12:00", "end": "18:00", "need": 2},
                   {"name": "C", "start": "18:00", "end": "24:00", "need": 2},
                   {"name": "D", "start": "00:00", "end": "06:00", "need": 2}],
        "period_start": "2027-01-01", "period_end": "2027-01-31",
        "rules": [
            _rule("max_consecutive", value=5),
            _rule("no_sequence", shift=["D", "A"]),
            _rule("unavailable", who=["직원01"], weekdays=["월"]),
            _rule("unavailable", who=["직원07"], dates=["2027-01-15", "2027-01-16"]),
        ],
        "other_requests": [],
    })
    t = time.perf_counter()
    r = solve(p)
    assert time.perf_counter() - t < 30
    assert hard_violations(p, r) == [] and all(len(v) <= p.need[k] for k, v in r.items())


def test_every_slot_gets_someone_when_short():
    p = _problem(SCENARIOS[1]["args"])
    r = solve(p)
    assert all(r[k] for k, need in p.need.items() if need > 0)
    assert sum(s.need - s.got for s in shortages(p, r)) == 6

def test_minute_level_shift_lengths_run_in_time():
    staff = ["김하나", "이두리", "박세나", "최네모", "정다온", "강여름", "조일곱", "윤여덟"]
    p = _problem({
        "staff": staff,
        "shifts": [{"name": "데이", "start": "07:00", "end": "15:10", "need": 2},
                   {"name": "이브닝", "start": "15:00", "end": "23:07", "need": 2},
                   {"name": "나이트", "start": "23:00", "end": "07:13", "need": 1}],
        "period_start": "2027-01-01", "period_end": "2027-01-31",
        "rules": [_rule("max_consecutive", value=5)],
        "other_requests": [],
    })
    t = time.perf_counter()
    r = solve(p)
    assert time.perf_counter() - t < 10
    assert hard_violations(p, r) == []

def _fake_runs(monkeypatch, rosters):
    calls = []

    def fake(problem):
        calls.append(1)
        return rosters[len(calls) - 1]

    monkeypatch.setattr(solve_module, "_solve_once", fake)
    return calls


A = {(0, "오픈"): ("민수",)}
B = {(0, "오픈"): ("지영",)}
C = {(0, "오픈"): ("서준",)}


@pytest.mark.parametrize("runs, want, n", [([A, A], A, 2), ([A, B, A], A, 3), ([A, B, B], B, 3),
                                           ([B, C, A], A, 3), ([C, A, B], A, 3)])
def test_solve_returns_the_roster_seen_twice_or_the_smallest(monkeypatch, runs, want, n):
    calls = _fake_runs(monkeypatch, runs)
    assert solve(None) == want and len(calls) == n
