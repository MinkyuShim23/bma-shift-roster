"""배치가 조건을 지켰는지 다시 세기, 빈 칸의 이유."""
from __future__ import annotations

from .model import HARD_KINDS, WEEKDAYS, Check, Problem, Roster, Rule, Shortage

ONE_PER_DAY = "한 사람은 하루에 한 근무"
NOT_OVER_NEED = "한 칸의 인원은 필요 인원 이하"


def _label(problem: Problem, d: int) -> str:
    day = problem.days[d]
    return f"{day.date.month}/{day.date.day}" if day.date else WEEKDAYS[day.weekday]


def _members(roster: Roster, d: int, shift: str) -> tuple[str, ...]:
    return roster.get((d, shift), ())


def _worked(problem: Problem, roster: Roster) -> dict[str, dict[int, list[str]]]:
    """이름 -> 날 index -> 그날 근무들 (근무 순서)."""
    out: dict[str, dict[int, list[str]]] = {n: {} for n in problem.staff}
    for day in problem.days:
        for s in problem.shifts:
            for n in _members(roster, day.index, s.name):
                out.setdefault(n, {}).setdefault(day.index, []).append(s.name)
    return out


def _weeks(problem: Problem) -> list[tuple[str, list[int]]]:
    """(주 이름표, 그 주의 날 index들). 월~일, 날짜 없는 1주는 한 주."""
    groups: dict[tuple, list[int]] = {}
    for day in problem.days:
        key = day.date.isocalendar()[:2] if day.date else ()
        groups.setdefault(key, []).append(day.index)
    return [(_label(problem, ds[0]), ds) for ds in groups.values()]


def _matches(problem: Problem, rule: Rule, d: int) -> bool:
    day = problem.days[d]
    return day.weekday in rule.weekdays or (day.date is not None and day.date in rule.dates)


def _on(days: dict[int, list[str]], d: int, only: tuple[str, ...]) -> bool:
    return d in days and (not only or any(s in only for s in days[d]))


def _violations(problem: Problem, roster: Roster, rule: Rule, worked) -> list[tuple[int, int, str]]:
    """(날 index, 직원 순서, where). 비어 있으면 지킴."""
    staff = problem.staff
    order = {n: i for i, n in enumerate(staff)}
    shifts = [s.name for s in problem.shifts]
    n_days = len(problem.days)
    out: list[tuple[int, int, str]] = []
    kind = rule.kind
    who = rule.who or staff

    def add(d: int, name: str, where: str) -> None:
        out.append((d, order.get(name, len(staff)), where))

    if kind == "unavailable":
        for d in range(n_days):
            if not _matches(problem, rule, d):
                continue
            for s in rule.shifts or shifts:
                for n in who:
                    if n in _members(roster, d, s):
                        add(d, n, f"{n} {_label(problem, d)} {s}")
    elif kind == "only_shift":
        for d in range(n_days):
            for s in shifts:
                for n in who:
                    if s not in rule.shifts and n in _members(roster, d, s):
                        add(d, n, f"{n} {_label(problem, d)} {s}")
    elif kind in ("max_days_week", "max_hours_week"):
        minutes = {s.name: s.minutes for s in problem.shifts}
        for label, ds in _weeks(problem):
            for n in who:
                days = worked.get(n, {})
                if kind == "max_days_week":
                    total = sum(1 for d in ds if d in days)
                    bad, where = total > rule.value, f"{n} {label} 주: {total}일"
                else:
                    total = sum(minutes[s] for d in ds for s in days.get(d, []))
                    limit = rule.value * 60
                    bad = total >= limit if rule.strict else total > limit
                    hours = total / 60
                    where = f"{n} {label} 주: {int(hours) if hours == int(hours) else round(hours, 1)}시간"
                if bad:
                    add(ds[0], n, where)
    elif kind == "max_consecutive":
        for n in who:
            days = worked.get(n, {})
            run_start = None
            for d in range(n_days):
                if not _on(days, d, rule.shifts):
                    run_start = None
                    continue
                if run_start is None:
                    run_start = d
                if d - run_start + 1 > rule.value:
                    end = d
                    while end + 1 < n_days and _on(days, end + 1, rule.shifts):
                        end += 1
                    add(d, n, f"{n} {_label(problem, run_start)}-{_label(problem, end)}: {end - run_start + 1}일")
                    break
    elif kind == "no_sequence":
        a, b = rule.shifts
        for d in range(n_days - 1):
            for n in staff:
                if n in _members(roster, d, a) and n in _members(roster, d + 1, b):
                    add(d, n, f"{n} {_label(problem, d)} {a} → {_label(problem, d + 1)} {b}")
    elif kind == "apart":
        x, y = rule.who
        for d in range(n_days):
            for s in shifts:
                m = _members(roster, d, s)
                if x in m and y in m:
                    add(d, x, f"{x}·{y} {_label(problem, d)} {s}")
    elif kind == "needs_partner":
        for d in range(n_days):
            for s in shifts:
                m = _members(roster, d, s)
                for n in who:
                    if n in m and not any(p in m for p in rule.partners):
                        add(d, n, f"{n} {_label(problem, d)} {s}")
    elif kind == "need":
        # 더 구체적인 need 조건에 덮인 칸(필요 인원이 이 조건의 값과 다른 칸)은 세지 않는다
        for d in range(n_days):
            if not _matches(problem, rule, d):
                continue
            for s in rule.shifts or shifts:
                got, need = len(_members(roster, d, s)), problem.need[(d, s)]
                if need == rule.value and got != need:
                    add(d, "", f"{_label(problem, d)} {s}: {got}명 (필요 {need}명)")
    elif kind == "fixed":
        for d in range(n_days):
            if not _matches(problem, rule, d):
                continue
            for s in rule.shifts:
                for n in who:
                    if n not in _members(roster, d, s):
                        add(d, n, f"{n} {_label(problem, d)} {s}")
    return out


def check(problem: Problem, roster: Roster) -> list[Check]:
    worked = _worked(problem, roster)
    order = {n: i for i, n in enumerate(problem.staff)}
    doubled = sorted(
        (d, order.get(n, len(order)), f"{n} {_label(problem, d)}")
        for n, days in worked.items() for d, ss in days.items() if len(ss) > 1
    )
    over = [
        (d, f"{_label(problem, d)} {s.name}: {len(_members(roster, d, s.name))}명 (필요 {problem.need[(d, s.name)]}명)")
        for d in range(len(problem.days)) for s in problem.shifts
        if len(_members(roster, d, s.name)) > problem.need[(d, s.name)]
    ]
    out = [
        Check(ONE_PER_DAY, not doubled, doubled[0][2] if doubled else "", True),
        Check(NOT_OVER_NEED, not over, over[0][1] if over else "", True),
    ]
    for rule in problem.rules:
        v = sorted(_violations(problem, roster, rule, worked))
        out.append(Check(rule.text, not v, v[0][2] if v else "", rule.kind in HARD_KINDS))
    return out


def hard_violations(problem: Problem, roster: Roster) -> list[Check]:
    return [c for c in check(problem, roster) if c.hard and not c.ok]


def _with_josa(name: str) -> str:
    last = name[-1]
    batchim = "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 != 0
    return name + ("과" if batchim else "와")


def _reason(problem: Problem, name: str, failed: Check) -> str | None:
    if failed.text == ONE_PER_DAY:
        return f"{name}: 같은 날 다른 근무"
    rule = next((r for r in problem.rules if r.text == failed.text), None)
    if rule is None:
        return None
    if rule.kind == "apart":
        other = next((w for w in rule.who if w != name), None)
        if other:
            return f"{name}: {_with_josa(other)} 같은 근무에 넣지 않음"
    body = failed.text
    for prefix in ("모두: ", "·".join(rule.who) + ": "):
        if body.startswith(prefix):
            body = body[len(prefix):]
            break
    return f"{name}: {body}"


def _first_failed(problem: Problem, bad: list[Check]) -> Check:
    """이유로 쓸 검사: 하루에 한 근무, unavailable, only_shift, 그 밖의 첫 검사 순서."""
    kinds = {r.text: r.kind for r in problem.rules}
    rank = lambda c: 0 if c.text == ONE_PER_DAY else {"unavailable": 1, "only_shift": 2}.get(kinds.get(c.text), 3)
    return min(bad, key=rank)


def shortages(problem: Problem, roster: Roster) -> list[Shortage]:
    out: list[Shortage] = []
    for day in problem.days:
        for s in problem.shifts:
            slot = (day.index, s.name)
            members = _members(roster, *slot)
            need = problem.need[slot]
            if len(members) >= need:
                continue
            reasons = []
            for n in problem.staff:
                if n in members:
                    continue
                trial = dict(roster)
                trial[slot] = tuple(m for m in problem.staff if m in members or m == n)
                bad = hard_violations(problem, trial)
                reason = _reason(problem, n, _first_failed(problem, bad)) if bad else None
                if reason:
                    reasons.append(reason)
            out.append(Shortage(day.index, s.name, need, len(members), tuple(reasons)))
    return out
