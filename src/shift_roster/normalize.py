"""도구 인자 -> Problem 또는 Notice."""
from __future__ import annotations

import datetime
import math
import re
import unicodedata

from .model import (
    MAX_DAYS, MAX_SHIFTS, MAX_STAFF, MIN_STAFF, WEEKDAYS,
    Day, Dropped, Notice, Problem, Rule, Shift,
)

KINDS = (
    "unavailable", "only_shift", "max_days_week", "max_hours_week", "max_consecutive",
    "no_sequence", "apart", "needs_partner", "need", "fixed",
)
HONORIFICS = ("이", "가", "는", "은", "씨", "님", "이는", "이가", "간호사", "쌤", "선생님", "매니저", "점장")
KIND_NAMES = {
    "unavailable": "근무 불가", "only_shift": "특정 근무만", "max_days_week": "주 근무일 상한",
    "max_hours_week": "주 근무 시간 상한", "max_consecutive": "연속 근무 상한",
    "no_sequence": "이어서 넣지 않는 근무", "apart": "같은 근무에 넣지 않음", "needs_partner": "함께 근무",
    "need": "필요 인원", "fixed": "고정 배치",
}
RELATIVE = re.compile(
    r"(?:\d{1,2}월 ?(?:첫째|둘째|셋째|넷째|다섯째|마지막) ?주|다다음 ?주|다음 ?주|담주|이번 ?주|다음 ?달|이번 ?달"
    r"|한 ?주 ?기준|일주일(?: ?기준)?|1주일|내일|모레|오늘)(?:\s*(?:근무표|동안|부터|까지))*")
EVERYONE = ("전원", "모두", "전체", "다들", "전 직원")
DATE_KINDS = ("unavailable", "need", "fixed")  # 요일·날짜를 쓰는 조건
MERGE_KINDS = ("unavailable", "only_shift", "max_days_week", "max_hours_week", "max_consecutive", "fixed")
EVERY_DAY = tuple(range(7))
REASON_UNKNOWN_KIND = "이 도구가 다루지 않는 조건입니다"
REASON_UNSATISFIABLE = "지킬 수 없는 조건입니다"
REASON_NO_PERIOD = "기간을 날짜로 적어야 반영할 수 있습니다"
REASON_OUTSIDE = "기간 밖의 날짜입니다"
REASON_RELATIVE = "기간을 날짜로 적어 주십시오 (예: 2026-12-14부터 2026-12-20까지)"
USAGE = (
    "근무표를 만들려면 직원 이름과 근무 시간대가 필요합니다.",
    "예: 2026년 12월 14일부터 12월 20일까지 카페 근무표. 직원은 민수, 지영, 서준. "
    "오픈 07시-15시 1명, 마감 15시-23시 1명. 민수는 화요일 불가.",
)


def _s(x) -> str:
    return "" if x is None else unicodedata.normalize("NFC", str(x)).strip()


def _list(x) -> list:
    if x is None:
        return []
    return list(x) if isinstance(x, (list, tuple)) else [x]


def _strs(x) -> list[str]:
    return [t for t in (_s(i) for i in _list(x)) if t]


def _dropped(text: str, reason: str) -> Dropped:
    return Dropped(text.replace("~", "-").rstrip(".!。 "), reason)


# ---- 시각, 날짜, 요일 ----

def parse_time(x) -> int | None:
    t = _s(x)
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", t)
    if m:
        h, mi = int(m[1]), int(m[2])
    else:
        m = re.fullmatch(r"(\d{1,2})시(?:\s*(?:(\d{1,2})분|(반)))?", t)
        if not m:
            return None
        h, mi = int(m[1]), 30 if m[3] else int(m[2] or 0)
    if mi > 59 or h > 24 or (h == 24 and mi):
        return None
    return (h % 24) * 60 + mi


def _md(x) -> tuple[int | None, int, int] | None:
    m = re.fullmatch(r"(?:(\d{4})-)?(\d{1,2})-(\d{1,2})", _s(x))
    return (int(m[1]) if m[1] else None, int(m[2]), int(m[3])) if m else None


def _make(y: int, m: int, d: int) -> datetime.date | None:
    try:
        return datetime.date(y, m, d)
    except ValueError:
        return None


def _nearest(m: int, d: int, anchor: datetime.date) -> datetime.date | None:
    cands = [c for y in (anchor.year - 1, anchor.year, anchor.year + 1) if (c := _make(y, m, d))]
    return min(cands, key=lambda c: (abs((c - anchor).days), c)) if cands else None


def parse_period(a, b, today: datetime.date):
    """(start, end) 또는 None(읽지 못함)."""
    pa, pb = _md(a), _md(b)
    if not pa or not pb:
        return None
    (ya, ma, da), (yb, mb, db) = pa, pb
    if ya is None and yb is None:
        start = _nearest(ma, da, today)
        end = _make(start.year, mb, db) if start else None
        if end and end < start:
            end = _make(start.year + 1, mb, db)
    elif ya is not None and yb is None:
        start = _make(ya, ma, da)
        end = _make(ya, mb, db)
        if start and end and end < start:
            end = _make(ya + 1, mb, db)
    elif ya is None:
        end = _make(yb, mb, db)
        start = _make(yb, ma, da)
        if start and end and start > end:
            start = _make(yb - 1, ma, da)
    else:
        start, end = _make(ya, ma, da), _make(yb, mb, db)
    return (start, end) if start and end else None


def _rule_date(x, period) -> datetime.date | str | None:
    """기간 안의 날짜, 기간 밖이면 표시 글, 읽지 못하면 None.
    연도 없는 날짜는 기간 안에 들어가는 해로 읽는다."""
    p = _md(x)
    if not p:
        return None
    y, m, d = p
    start, end = period
    if y is not None:
        c = _make(y, m, d)
        if c is None or start <= c <= end:
            return c
        return f"{m}/{d}" if start.year <= y <= end.year else c.isoformat()
    if _make(2000, m, d) is None:  # 2000년은 윤년이라 02-29 도 읽는다
        return None
    for yr in range(start.year, end.year + 1):
        c = _make(yr, m, d)
        if c and start <= c <= end:
            return c
    return f"{m}/{d}"


def parse_weekdays(items) -> tuple[int, ...] | None:
    out: set[int] = set()
    for w in _strs(items):
        if w == "주말":
            out |= {5, 6}
        elif w == "평일":
            out |= {0, 1, 2, 3, 4}
        else:
            name = w[:-2] if w.endswith("요일") else w
            if name not in WEEKDAYS:
                return None
            out.add(WEEKDAYS.index(name))
    return tuple(sorted(out))


# ---- 이름 ----

def resolve_name(name: str, staff: list[str]) -> str | None | bool:
    """직원 이름. 없으면 None, 2명 이상이면 False."""
    if name in staff:
        return name
    found = {name[: -len(h)].rstrip() for h in HONORIFICS if name.endswith(h) and len(name) > len(h)} & set(staff)
    if len(found) == 1:
        return next(iter(found))
    return False if len(found) > 1 else None


# ---- 조건 ----

def _is_relative_period(text: str) -> bool:
    t = text.rstrip(".!?。 ")
    if "날짜" in t and any(w in t for w in ("정해지지 않", "미정", "날짜 없", "날짜가 없", "날짜는 없")):
        return True
    return len(t) <= 15 and RELATIVE.fullmatch(t) is not None


def _days_label(weekdays, dates, outside=()) -> str:
    return "·".join([WEEKDAYS[w] for w in weekdays] + [f"{d.month}/{d.day}" for d in dates] + list(outside))


def _pre(kind, who, staff) -> str:
    """문장 앞말. 전원이면 「모두: 」 (max_consecutive 는 앞말 없음)."""
    if who and set(who) == set(staff) and kind != "apart":
        return "" if kind == "max_consecutive" else "모두: "
    return f"{'·'.join(who)}: "


def _rule_text(kind, who, shifts, value, strict, partners, pre, days_label) -> str:
    sh = "·".join(shifts)
    w = "·".join(who)
    if kind == "unavailable":
        if sh and days_label == _days_label(EVERY_DAY, ()):  # 기간 내내 그 근무 불가: 요일을 쓰지 않는다
            days_label = ""
        return f"{pre}{' '.join(x for x in (days_label, sh) if x)} 근무 불가"
    if kind == "only_shift":
        return f"{pre}{sh}만 근무"
    if kind == "max_days_week":
        return f"{pre}한 주(월-일) {value}일까지"
    if kind == "max_hours_week":
        return f"{pre}한 주(월-일) {value}시간{' 미만' if strict else '까지'}"
    if kind == "max_consecutive":
        return f"{pre}{sh + ' 연속' if sh else '연속 근무'} {value}일까지"
    if kind == "no_sequence":
        return f"{shifts[0]} 다음 날 {shifts[1]} 없음"
    if kind == "apart":
        return f"{w}: 같은 근무에 넣지 않음"
    if kind == "needs_partner":
        return f"{pre}{'·'.join(partners)} 중 1명과 함께"
    if kind == "need":
        return f"{days_label}{' ' + sh if sh else ''}: {value}명"
    return f"{pre}{days_label} {sh} 고정"  # fixed


def build_rule(raw, staff, shift_names, period, use_hours) -> list[Rule | Dropped]:
    """조건 1개 -> Rule 과 Dropped 들. 기간 밖의 날짜는 Dropped 로 따로 적는다."""
    kind = _s(raw.get("kind"))
    who_raw = [] if kind == "no_sequence" else _strs(raw.get("who"))  # no_sequence 는 모든 직원에게 적용
    target = "·".join(who_raw) or "·".join(_strs(raw.get("shift")))
    label = KIND_NAMES.get(kind, kind)
    desc = f"{label}: {target}" if target else label

    def fail(reason):
        return [_dropped(desc, reason)]

    if kind not in KINDS:
        return fail(REASON_UNKNOWN_KIND)
    everyone = any(w in EVERYONE for w in who_raw)
    names: list[str] = []
    for n in ([] if everyone else who_raw):
        r = resolve_name(n, staff)
        if r is None:
            return fail("직원 목록에 없는 이름입니다")
        if r is False:
            return fail("어느 직원인지 정할 수 없는 이름입니다")
        names.append(r)
    partners: list[str] = []
    for n in _strs(raw.get("partners")):
        r = resolve_name(n, staff)
        if not isinstance(r, str):
            return fail("직원 목록에 없는 이름입니다" if r is None else "어느 직원인지 정할 수 없는 이름입니다")
        partners.append(r)
    if everyone or (not names and kind in ("max_days_week", "max_hours_week", "max_consecutive")):
        names = list(staff)
    who = tuple(sorted(set(names)))
    if kind == "needs_partner" and partners and len(who) == 1:  # 여러 명이면 partners 에 든 사람은 스스로 지킨다
        partners = [p for p in partners if p not in who]
        if not partners:
            return fail("함께할 사람을 적어 주십시오")
    if kind == "needs_partner" and who and set(who) <= set(partners):  # 모두가 스스로 지키는 빈 조건
        return fail("함께할 사람을 적어 주십시오")
    if kind == "apart":
        if len(who) != 2:
            return fail("두 사람의 이름이 필요합니다")
    elif kind == "no_sequence":
        pass
    elif kind not in ("need", "max_consecutive") and not who:
        return fail("직원 이름이 필요합니다")
    shifts = _strs(raw.get("shift"))
    if any(s not in shift_names for s in shifts):
        return fail("근무 목록에 없는 이름입니다")
    if kind == "no_sequence":
        if len(shifts) != 2:
            return fail("근무 이름 2개가 필요합니다")
    elif kind == "need" and set(shifts) == shift_names:  # 모든 근무를 적은 need 는 근무 지정이 없는 것이다
        shifts = []
    else:
        shifts = sorted(set(shifts))
    if kind in ("only_shift", "fixed") and not shifts:
        return fail("근무 이름이 필요합니다")
    if kind == "needs_partner" and not partners:
        return fail("함께할 직원 이름이 필요합니다")
    raw_dates = _strs(raw.get("dates"))
    if raw_dates and period is None:
        return fail(REASON_NO_PERIOD)
    weekdays = parse_weekdays(raw.get("weekdays"))
    if weekdays is None:
        return fail("요일을 읽지 못했습니다")
    dates, outside = [], []
    for d in raw_dates:
        dd = _rule_date(d, period)
        if dd is None:
            return fail("날짜를 읽지 못했습니다")
        (outside if isinstance(dd, str) else dates).append(dd)
    dates = tuple(sorted(set(dates)))
    outside = sorted(set(outside), key=lambda t: [int(x) for x in re.findall(r"\d+", t)])
    if kind == "unavailable" and shifts and not outside and (
            (not weekdays and not dates) or len(weekdays) == 7
            or (period and not weekdays and len(dates) == (period[1] - period[0]).days + 1)):
        weekdays, dates = EVERY_DAY, ()  # 기간 내내 그 근무 불가는 한 모양으로
    if kind in DATE_KINDS and not weekdays and not dates and not outside:
        return fail("요일이나 날짜가 필요합니다")
    value = None
    if kind in ("max_days_week", "max_hours_week", "max_consecutive", "need"):
        v = raw.get("value")
        if v is None or isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v != int(v) or v < 0:
            return fail("0 이상의 정수가 필요합니다")
        value = int(v)
    if kind == "max_hours_week" and not use_hours:
        return fail("근무 시간이 필요합니다")
    strict = bool(raw.get("strict")) and kind == "max_hours_week"
    if strict and value <= 0:  # 「0시간 미만」은 빈 근무표도 지키지 못한다
        return fail(REASON_UNSATISFIABLE)
    pre = _pre(kind, who, staff)
    partners = sorted(set(partners))
    out: list[Rule | Dropped] = []
    if outside and kind in DATE_KINDS:
        out.append(_dropped(_rule_text(kind, who, shifts, value, strict, partners, pre,
                                       _days_label((), (), outside)), REASON_OUTSIDE))
    if weekdays or dates or kind not in DATE_KINDS:
        out.append(Rule(kind, who, tuple(shifts), weekdays, dates, value, strict, tuple(partners),
                        _rule_text(kind, who, shifts, value, strict, partners, pre, _days_label(weekdays, dates))))
    return out


def _sort_key(r: Rule):
    return (r.kind, r.who, r.shifts, r.weekdays, r.dates, -1 if r.value is None else r.value, r.strict, r.partners)


def _merge_who(rules: dict, staff: list[str]) -> dict:
    """대상만 다른 조건을 1개로 합친다. 모델이 사람마다 조건을 나눠 써도 같은 글이 나온다."""
    groups: dict[tuple, list[Rule]] = {}
    for k, r in rules.items():
        key = (r.kind, r.shifts, r.weekdays, r.dates, r.value, r.strict) if r.kind in MERGE_KINDS and r.who else k
        groups.setdefault(key, []).append(r)
    out: dict[tuple, Rule] = {}
    for rs in groups.values():
        r = rs[0]
        if len(rs) > 1:
            who = tuple(sorted({w for x in rs for w in x.who}))
            r = Rule(r.kind, who, r.shifts, r.weekdays, r.dates, r.value, r.strict, (),
                     _rule_text(r.kind, who, r.shifts, r.value, r.strict, (), _pre(r.kind, who, staff),
                                _days_label(r.weekdays, r.dates)))
        out[_sort_key(r)] = r
    return out


def _need_table(days, shifts, names, rules) -> tuple[dict, list[str]]:
    """need 조건을 반영한 필요 인원과 충돌 문장들.
    구체적인 것이 이긴다: 요일·전체 근무, 요일·지정 근무, 날짜·전체 근무, 날짜·지정 근무 순서로 덮는다.
    같은 단계에서는 가리키는 날(요일 수 + 날짜 수)이 적은 조건이 덮는다. 날의 수가 같고 값이 다르면 충돌이다."""
    need = {(d.index, s.name): s.need for d in days for s in shifts}
    conflicts: list[str] = []
    for tier in range(4):
        owner: dict[tuple[int, str], Rule] = {}
        tier_rules = [r for r in rules if r.kind == "need" and 2 * bool(r.dates) + bool(r.shifts) == tier]
        tier_rules.sort(key=lambda r: -(len(r.weekdays) + len(r.dates)))  # 넓은 것 먼저 (정렬은 안정)
        for r in tier_rules:
            for d in days:
                if d.weekday in r.weekdays or d.date in r.dates:
                    for n in r.shifts or names:
                        first = owner.get((d.index, n))
                        if (first is not None and first.value != r.value
                                and len(first.weekdays) + len(first.dates) == len(r.weekdays) + len(r.dates)):
                            conflicts.append(f"필요 인원 조건이 서로 다릅니다: 「{first.text}」, 「{r.text}」")
                        owner[(d.index, n)] = r
                        need[(d.index, n)] = r.value
    return need, list(dict.fromkeys(conflicts))


# ---- 본체 ----

def normalize(args: dict, today: datetime.date) -> Problem | Notice:
    args = args if isinstance(args, dict) else {}
    staff_in = _strs(args.get("staff"))
    shifts_in = [s for s in _list(args.get("shifts")) if isinstance(s, dict) and _s(s.get("name"))]
    if not staff_in or not shifts_in:
        return Notice("usage", USAGE)

    problems: list[str] = []
    if not MIN_STAFF <= len(staff_in) <= MAX_STAFF:
        problems.append(f"직원은 {MIN_STAFF}명 이상 {MAX_STAFF}명 이하로 적어 주십시오 (지금 {len(staff_in)}명).")
    if len(set(staff_in)) != len(staff_in):
        problems.append("같은 이름의 직원이 있습니다. 이름을 서로 다르게 적어 주십시오.")
    if len(shifts_in) > MAX_SHIFTS:
        problems.append(f"근무 시간대는 {MAX_SHIFTS}개 이하로 적어 주십시오 (지금 {len(shifts_in)}개).")
    names = [_s(s["name"]) for s in shifts_in]
    if len(set(names)) != len(names):
        problems.append("같은 이름의 근무가 있습니다. 근무 이름을 서로 다르게 적어 주십시오.")

    dropped: list[Dropped] = []
    shifts: list[Shift] = []
    for s, name in zip(shifts_in, names):
        st, en = s.get("start"), s.get("end")
        a, b = (parse_time(st), parse_time(en)) if (_s(st) or _s(en)) else (None, None)
        if (_s(st) or _s(en)) and (a is None or b is None):
            dropped.append(_dropped(f"{name}: {_s(st)}-{_s(en)}", "근무 시간을 읽지 못했습니다"))
            a = b = None
        try:
            need = int(s.get("need") or 0)
        except (TypeError, ValueError, OverflowError):
            need = -1
        if need < 0 or need > len(staff_in):
            problems.append(f"「{name}」의 필요 인원은 0명 이상 직원 수({len(staff_in)}명) 이하로 적어 주십시오.")
        shifts.append(Shift(name, a, b, need))
    use_hours = all(s.minutes is not None for s in shifts)

    ps, pe = _s(args.get("period_start")), _s(args.get("period_end"))
    period = None
    if ps or pe:
        period = parse_period(ps, pe, today) if ps and pe else None
        if period is None:
            problems.append("기간은 시작일과 종료일을 YYYY-MM-DD 형태로 함께 적어 주십시오.")
        else:
            n = (period[1] - period[0]).days + 1
            if n < 1:
                problems.append("시작일이 종료일보다 늦습니다. 날짜를 고쳐 주십시오.")
            elif n > MAX_DAYS:
                problems.append(f"기간은 {MAX_DAYS}일 이하로 적어 주십시오 (지금 {n}일).")

    rules: dict[tuple, Rule] = {}
    for raw in _list(args.get("rules")):
        if not isinstance(raw, dict):
            continue
        for r in build_rule(raw, staff_in, set(names), period, use_hours):
            if isinstance(r, Dropped):
                dropped.append(r)
                continue
            if r.kind == "need" and r.value > len(staff_in):
                problems.append(f"「{r.text}」: 필요 인원이 직원 수({len(staff_in)}명)보다 많습니다.")
            rules[_sort_key(r)] = r
    rules = _merge_who(rules, staff_in)
    if problems:
        return Notice("range", tuple(problems))

    for t in _strs(args.get("other_requests")):
        # 기간이 없으면 상대 기간 표현이 든 문장 전체가 와도 날짜로 적으라고 안내한다 (예: 「다음 주 근무표 짜 줘」)
        relative = _is_relative_period(t) or (period is None and RELATIVE.search(t) is not None)
        dropped.append(_dropped(t, REASON_RELATIVE if relative else REASON_UNKNOWN_KIND))

    if period:
        days = tuple(Day(i, period[0] + datetime.timedelta(i), (period[0].weekday() + i) % 7)
                     for i in range((period[1] - period[0]).days + 1))
    else:
        days = tuple(Day(i, None, i) for i in range(7))
    ordered = tuple(rules[k] for k in sorted(rules))
    need, conflicts = _need_table(days, shifts, names, ordered)
    if conflicts:
        return Notice("range", tuple(conflicts))
    return Problem(tuple(staff_in), tuple(shifts), days, need, ordered,
                   tuple(sorted(set(dropped), key=lambda d: (d.text, d.reason))), use_hours)

