"""CP-SAT 모델과 풀이."""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass

from ortools.sat.python import cp_model

from .model import WEEKDAYS, Day, Problem, Roster

SEED = 0
WORKERS = 1
STAGE1_TIME = 2.0  # max_deterministic_time
STAGE2_TIME = 2.0  # max_deterministic_time. 잰 값: Task 5 보고서
STAGE3_TIME = 0.5  # max_deterministic_time
EMPTY_WEIGHT = 1_000_000  # 1단계: 모자란 인원 1명이 가장 무겁다
UNMET_WEIGHT = 1_000  # 다음은 못 지킨 fixed 1개, 그다음은 아무도 없는 칸 1개
TIE_MOD = 997  # 3단계 동률 가중치는 1..997
MIN_GCD = 10  # 근무 길이의 최대공약수(분)가 이보다 작으면 고른 배분의 단위를 30분으로 반올림한다


@dataclass
class Built:
    """풀이 모델과 그 식. solve() 는 단계마다 앞 단계의 값을 고정하는 제약을 model 에 더한다."""
    model: cp_model.CpModel
    x: dict[tuple[str, int, str], cp_model.IntVar]  # (이름, 날 index, 근무 이름) -> 0/1
    empty: cp_model.LinearExprT  # 모든 칸의 모자란 인원 합
    unmet: cp_model.LinearExprT  # 못 지킨 fixed 배치 수 (fixed 가 없으면 정수 0)
    uncovered: dict[tuple[int, str], cp_model.IntVar]  # need > 0 인 칸 -> 아무도 없으면 1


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
    uncovered = {}
    for d in days:
        for s in shifts:
            if problem.need[(d, s)] > 0:
                z = uncovered[d, s] = m.new_bool_var(f"z_{d}_{s}")
                m.add(z >= 1 - sum(x[n, d, s] for n in staff))
    return Built(m, x, empty, sum(unmet), uncovered)


def _solve(built: Built, limit: float) -> cp_model.CpSolver | None:
    """해를 찾으면 solver, 못 찾으면 None."""
    solver = cp_model.CpSolver()
    solver.parameters.num_workers = WORKERS
    solver.parameters.random_seed = SEED
    solver.parameters.max_deterministic_time = limit
    if solver.solve(built.model) not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None
    return solver


def tie_weight(name: str, day: Day, shift: str) -> int:
    key = f"{name}|{day.date.isoformat() if day.date else WEEKDAYS[day.weekday]}|{shift}"
    return int(hashlib.sha256(key.encode()).hexdigest()[:8], 16) % TIE_MOD + 1


def _spread(m: cp_model.CpModel, qs: list, top: int, pairs: list) -> tuple[cp_model.LinearExprT, int]:
    """모든 두 사람 쌍의 |q_p - q_r| 합과 그 최댓값. top 은 q_p 하나의 최댓값.
    pairs 에 (차이 변수, q_p - q_r) 를 더한다 (hint 용)."""
    devs = []
    for i, a in enumerate(qs):
        for b in qs[i + 1:]:
            dev = m.new_int_var(0, top, "")
            m.add_abs_equality(dev, a - b)
            devs.append(dev)
            pairs.append((dev, a - b))
    return sum(devs), len(devs) * top


def _fairness(problem: Problem, built: Built) -> tuple[cp_model.LinearExprT, int, list]:
    """100 * 근무량 편차 + 10 * 주말 편차 + 근무 종류 편차. 식, 최댓값, 차이 변수 쌍을 돌려준다."""
    m, x = built.model, built.x
    staff = sorted(problem.staff)
    days = range(len(problem.days))
    shifts = [s.name for s in problem.shifts]
    if problem.use_hours:
        g = math.gcd(*(s.minutes for s in problem.shifts))
        if g < MIN_GCD:  # 분 단위 길이는 계수가 커져 풀이가 느려진다. 시간 상한 제약은 분 그대로 둔다
            unit = {s.name: max(1, (s.minutes + 15) // 30) for s in problem.shifts}
        else:
            unit = {s.name: s.minutes // g for s in problem.shifts}
    else:
        unit = dict.fromkeys(shifts, 1)
    weekend = [d for d in days if problem.days[d].weekday >= 5]
    pairs: list = []

    work, work_max = _spread(
        m, [sum(unit[s] * x[n, d, s] for d in days for s in shifts) for n in staff],
        len(problem.days) * max(unit.values()), pairs)
    wend, wend_max = _spread(
        m, [sum(x[n, d, s] for d in weekend for s in shifts) for n in staff], len(weekend), pairs)
    kind, kind_max = 0, 0
    for s in shifts:
        e, top = _spread(m, [sum(x[n, d, s] for d in days) for n in staff], len(problem.days), pairs)
        kind, kind_max = kind + e, kind_max + top
    return 100 * work + 10 * wend + kind, 100 * work_max + 10 * wend_max + kind_max, pairs


def _stage(built: Built, objective, top: int, limit: float, hint: dict) -> cp_model.CpSolver | None:
    """hint (변수 -> 값) 를 주고 objective 를 최소화한다."""
    assert top < 2**62
    m = built.model
    m.clear_hints()
    for v, value in hint.items():
        m.add_hint(v, value)
    m.minimize(objective)
    return _solve(built, limit)


def _all_values(m: cp_model.CpModel, solver: cp_model.CpSolver) -> dict:
    """모델의 모든 변수의 값. 다음 단계에 완전한 해를 hint 로 준다."""
    return {
        v: solver.value(v)
        for v in map(m.get_int_var_from_proto_index, range(len(m.proto.variables)))
    }


def _roster(problem: Problem, built: Built, solver: cp_model.CpSolver) -> Roster:
    return {
        (d.index, s.name): tuple(n for n in problem.staff if solver.value(built.x[n, d.index, s.name]))
        for d in problem.days for s in problem.shifts
    }


def _key(roster: Roster) -> tuple:
    return tuple(sorted(roster.items()))


def solve(problem: Problem) -> Roster:
    """같은 입력에 같은 근무표를 내기 위한 확인. 풀이를 두 번 하고 같으면 그 근무표를 낸다.
    다르면 세 번째 풀이를 하고 두 번 나온 근무표를 낸다. 셋이 모두 다르면 _key 가 가장 작은 근무표를 낸다."""
    first, second = _solve_once(problem), _solve_once(problem)
    if first == second:
        return first
    third = _solve_once(problem)
    if third in (first, second):
        return third
    return min((first, second, third), key=_key)


def _solve_once(problem: Problem) -> Roster:
    """1단계 모자란 인원, 못 지킨 fixed, 아무도 없는 칸, 2단계 고른 배분, 3단계 동률 가중치. 앞 단계의 값은 고정한다.
    2·3단계가 해를 못 찾으면 앞 단계의 근무표를 낸다. 1단계만 실패할 수 있다."""
    built = build(problem)
    m, x = built.model, built.x

    # 빈 근무표는 늘 조건을 지키므로 1단계의 hint 는 배치 모두 0, 아무도 없는 칸 모두 1.
    uncovered = sum(built.uncovered.values())
    first = _stage(built, EMPTY_WEIGHT * built.empty + UNMET_WEIGHT * built.unmet + uncovered,
                   EMPTY_WEIGHT * sum(problem.need.values()) + UNMET_WEIGHT * len(x) + len(built.uncovered),
                   STAGE1_TIME, {**dict.fromkeys(x.values(), 0), **dict.fromkeys(built.uncovered.values(), 1)})
    if first is None:
        raise RuntimeError("근무표를 찾지 못했습니다")
    m.add(built.empty == first.value(built.empty))
    m.add(built.unmet == first.value(built.unmet))
    m.add(uncovered == first.value(uncovered))

    hint = _all_values(m, first)
    fair, fair_top, pairs = _fairness(problem, built)
    hint.update((dev, abs(first.value(diff))) for dev, diff in pairs)
    second = _stage(built, fair, fair_top, STAGE2_TIME, hint)
    if second is None:
        return _roster(problem, built, first)
    m.add(fair == second.value(fair))

    tie = sum(tie_weight(n, problem.days[d], s) * v for (n, d, s), v in x.items())
    third = _stage(built, tie, TIE_MOD * len(x), STAGE3_TIME, _all_values(m, second))
    return _roster(problem, built, third or second)
