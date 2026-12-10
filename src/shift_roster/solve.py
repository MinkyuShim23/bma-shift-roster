"""CP-SAT 모델과 풀이."""
from __future__ import annotations

from dataclasses import dataclass

from ortools.sat.python import cp_model

from .model import Problem, Roster

SEED = 0
WORKERS = 1
STAGE1_TIME = 2.0  # max_deterministic_time
EMPTY_WEIGHT = 1000  # 1단계: 빈 칸 1개가 못 지킨 fixed 1개보다 무겁다


@dataclass
class Built:
    model: cp_model.CpModel
    x: dict[tuple[str, int, str], cp_model.IntVar]  # (이름, 날 index, 근무 이름) -> 0/1
    empty: cp_model.LinearExprT  # 모든 칸의 모자란 인원 합
    unmet: cp_model.LinearExprT  # 못 지킨 fixed 배치 수 (fixed 가 없으면 정수 0)


def _matches(problem: Problem, rule, d: int) -> bool:
    day = problem.days[d]
    return day.weekday in rule.weekdays or (day.date is not None and day.date in rule.dates)


def _weeks(problem: Problem) -> list[list[int]]:
    groups: dict[tuple, list[int]] = {}
    for day in problem.days:
        groups.setdefault(day.date.isocalendar()[:2] if day.date else (), []).append(day.index)
    return list(groups.values())


def build(problem: Problem) -> Built:
    """지켜야 하는 조건은 제약으로, 빈 칸과 못 지킨 fixed 는 식으로 만든다."""
    m = cp_model.CpModel()
    staff = sorted(problem.staff)
    days = range(len(problem.days))
    shifts = [s.name for s in problem.shifts]
    x = {(n, d, s): m.new_bool_var(f"x_{n}_{d}_{s}") for n in staff for d in days for s in shifts}
    for v in x.values():
        m.add_hint(v, 0)  # 빈 근무표는 늘 조건을 지키므로 첫 해가 바로 있다

    # 기본 규칙: 한 사람은 하루에 한 근무. 한 칸의 인원은 need 이하.
    for n in staff:
        for d in days:
            m.add(sum(x[n, d, s] for s in shifts) <= 1)
    for d in days:
        for s in shifts:
            m.add(sum(x[n, d, s] for n in staff) <= problem.need[(d, s)])

    minutes = {s.name: s.minutes for s in problem.shifts}
    weeks = _weeks(problem)
    unmet = []
    for rule in problem.rules:
        who = sorted(rule.who or problem.staff)
        k = rule.kind
        if k == "unavailable":
            for n in who:
                for d in days:
                    if _matches(problem, rule, d):
                        for s in rule.shifts or shifts:
                            m.add(x[n, d, s] == 0)
        elif k == "only_shift":
            for n in who:
                for d in days:
                    for s in shifts:
                        if s not in rule.shifts:
                            m.add(x[n, d, s] == 0)
        elif k == "max_days_week":
            for n in who:
                for ds in weeks:
                    m.add(sum(x[n, d, s] for d in ds for s in shifts) <= rule.value)
        elif k == "max_hours_week":
            limit = rule.value * 60 - (1 if rule.strict else 0)
            for n in who:
                for ds in weeks:
                    m.add(sum(minutes[s] * x[n, d, s] for d in ds for s in shifts) <= limit)
        elif k == "max_consecutive":
            on = rule.shifts or shifts
            for n in who:
                for d0 in range(len(problem.days) - rule.value):
                    window = range(d0, d0 + rule.value + 1)
                    m.add(sum(x[n, d, s] for d in window for s in on) <= rule.value)
        elif k == "no_sequence":
            a, b = rule.shifts
            for n in sorted(problem.staff):
                for d in range(len(problem.days) - 1):
                    m.add(x[n, d, a] + x[n, d + 1, b] <= 1)
        elif k == "apart":
            p, q = rule.who
            for d in days:
                for s in shifts:
                    m.add(x[p, d, s] + x[q, d, s] <= 1)
        elif k == "needs_partner":
            for n in who:
                for d in days:
                    for s in shifts:
                        m.add(x[n, d, s] <= sum(x[p, d, s] for p in rule.partners))
        elif k == "fixed":
            for n in who:
                for d in days:
                    if _matches(problem, rule, d):
                        for s in rule.shifts:
                            unmet.append(1 - x[n, d, s])

    empty = sum(problem.need[(d, s)] - sum(x[n, d, s] for n in staff) for d in days for s in shifts)
    return Built(m, x, empty, sum(unmet))


def _solve(built: Built, time: float) -> cp_model.CpSolver:
    solver = cp_model.CpSolver()
    solver.parameters.num_workers = WORKERS
    solver.parameters.random_seed = SEED
    solver.parameters.max_deterministic_time = time
    if solver.solve(built.model) not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError("근무표를 찾지 못했습니다")
    return solver


def _roster(problem: Problem, built: Built, solver: cp_model.CpSolver) -> Roster:
    return {
        (d.index, s.name): tuple(n for n in problem.staff if solver.value(built.x[n, d.index, s.name]))
        for d in problem.days for s in problem.shifts
    }


def solve(problem: Problem) -> Roster:
    built = build(problem)
    built.model.minimize(EMPTY_WEIGHT * built.empty + built.unmet)
    return _roster(problem, built, _solve(built, STAGE1_TIME))
