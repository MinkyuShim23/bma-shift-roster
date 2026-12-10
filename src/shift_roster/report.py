"""Markdown 보고서와 안내문. 글 전체가 같은 입력에 같은 글자로 나와야 한다."""
from __future__ import annotations

from .model import MAX_REPORT, WEEKDAYS, Check, Notice, Problem, Roster, Shift, Shortage

TITLE_USAGE = "# 우리 가게 근무표 사용법"
TITLE_RANGE = "# 입력을 확인해 주십시오"
TITLE_ERROR = "# 근무표를 만들지 못했습니다"
TITLE_SPLIT = "# 근무표를 나눠서 만들어야 합니다"

USAGE = "\n".join([
    TITLE_USAGE,
    "",
    "직원과 근무 시간대, 인원, 조건을 문장으로 적으면 근무표를 만들어 드립니다.",
    "만든 근무표가 조건을 지켰는지 점검표로 함께 드립니다.",
    "",
    "다음 4가지를 적어 주십시오.",
    "- 직원 이름",
    "- 근무 시간대와 필요 인원",
    "- 기간 (시작일과 종료일)",
    "- 조건 (쉬는 날, 주 최대 근무일 등)",
    "",
    "예시: 2026년 12월 14일부터 12월 20일까지 카페 근무표 짜 줘. 직원은 민수, 지영, 서준, 하은, 도윤. "
    "오픈 07시-15시 1명, 마감 15시-23시 2명. 민수는 화요일 목요일 불가. 지영이는 주 20시간까지. "
    "마감한 다음 날 오픈은 넣지 말아 줘.",
    "",
    "근무 시간이나 수당이 맞는지는 판단하지 않습니다.",
])

BASIS = (
    "- 한 사람은 하루에 한 근무만 합니다. 근무량, 주말 근무, 근무 종류를 고르게 나눴습니다.",
    "- 이 표는 입력한 조건만 반영합니다. 근로시간과 수당에 관한 판단은 하지 않습니다.",
)
FENCE = "`" * 3
FULLWIDTH_DIGITS = "０１２３４５６７８９"
SHIFT_DIGITS = "１２３４"
OFF = "－"
CUT = 30  # 4절을 줄일 때 글마다 남기는 글자 수
MAX_DROPPED = 5  # 4절을 줄일 때 남기는 줄 수
MAX_EMPTY = 10  # 빈 칸을 한 줄로 줄일 때 적는 칸 수
LEVELS = 8  # 0: 줄이지 않음. 1-7: 줄이는 단계 (a)-(g)


def _t(text: str) -> str:
    """사용자가 준 글을 표와 목록 한 줄에 넣을 수 있게 정리한다."""
    return " ".join(text.replace("|", "/").split())


def _clean(text: str) -> str:
    return text.replace("~", "-")


def render_notice(notice: Notice) -> str:
    if notice.kind == "usage":
        return _clean(USAGE)
    if notice.kind == "range":
        return _clean("\n".join([TITLE_RANGE, "", *(f"- {_t(line)}" for line in notice.lines)]))
    return _clean("\n".join([TITLE_ERROR, "", *notice.lines]))


def _split_notice(problem: Problem) -> str:
    how = ("기간을 둘로 나누어 두 번 요청해 주십시오." if len(problem.days) >= 8
           else "직원 수나 근무 수를 줄여 다시 요청해 주십시오.")
    return "\n".join([
        TITLE_SPLIT, "",
        f"결과가 길어 한 번에 보여 드릴 수 없습니다 ({len(problem.days)}일, 직원 {len(problem.staff)}명). {how}",
    ])


def _day_label(problem: Problem, d: int) -> str:
    day = problem.days[d]
    if day.date is None:
        return WEEKDAYS[day.weekday]
    return f"{day.date.month}/{day.date.day}({WEEKDAYS[day.weekday]})"


def _title(problem: Problem) -> str:
    first, last = problem.days[0], problem.days[-1]
    if first.date is None:
        return "# 근무표: 1주 (월-일)"
    year = f"{last.date.year}-" if last.date.year != first.date.year else ""
    return (f"# 근무표: {first.date.isoformat()}({WEEKDAYS[first.weekday]})부터 "
            f"{year}{last.date.month:02d}-{last.date.day:02d}({WEEKDAYS[last.weekday]})까지")


def _shift_header(s: Shift) -> str:
    name = _t(s.name)
    if s.start is None or s.end is None:
        return name
    end = s.end or 1440  # 끝 시각 00:00 은 24시로 쓴다
    if s.start % 60 == 0 and end % 60 == 0:
        return f"{name} {s.start // 60:02d}-{end // 60:02d}"
    return f"{name} {s.start // 60:02d}:{s.start % 60:02d}-{end // 60:02d}:{end % 60:02d}"


def _members(roster: Roster, d: int, shift: str) -> tuple[str, ...]:
    return roster.get((d, shift), ())


def _cell(problem: Problem, roster: Roster, d: int, shift: str) -> str:
    need = problem.need[(d, shift)]
    if need == 0:
        return "-"
    names = [_t(n) for n in _members(roster, d, shift)]
    if len(names) < need:
        names.append(f"({need - len(names)}명 부족)")
    return ", ".join(names)


def _date_rows(problem: Problem, roster: Roster) -> list[str]:
    lines = ["| " + " | ".join(["날짜", *(_shift_header(s) for s in problem.shifts)]) + " |",
             "| " + " | ".join(["---"] * (len(problem.shifts) + 1)) + " |"]
    for day in problem.days:
        cells = [_cell(problem, roster, day.index, s.name) for s in problem.shifts]
        lines.append("| " + " | ".join([_day_label(problem, day.index), *cells]) + " |")
    return lines


def _fullwidth(n: int) -> str:
    return "".join(FULLWIDTH_DIGITS[int(c)] for c in str(n))


def _person_rows(problem: Problem, roster: Roster) -> list[str]:
    names = [s.name for s in problem.shifts]
    if len({_t(n)[0] for n in names}) == len(names):
        symbol = {n: _t(n)[0] for n in names}
    else:
        symbol = {n: SHIFT_DIGITS[i] for i, n in enumerate(names)}
    width = max(len(_t(n)) for n in problem.staff)
    prefix = "　" * width + " "
    def weeks(cells: list[str]) -> str:
        return "".join((" " if i and d.weekday == 0 else "") + c for i, (d, c) in enumerate(zip(problem.days, cells)))

    lines = [
        prefix + weeks([_fullwidth(d.date.day % 10) for d in problem.days]),
        prefix + weeks([WEEKDAYS[d.weekday] for d in problem.days]),
    ]
    for person in problem.staff:
        marks = []
        for day in problem.days:
            worked = [n for n in names if person in _members(roster, day.index, n)]
            marks.append(symbol[worked[0]] if worked else OFF)
        lines.append(_t(person) + "　" * (width - len(_t(person))) + " " + weeks(marks))
    legend = ", ".join([*(f"{symbol[n]}={_t(n)}" for n in names), f"{OFF}=쉼"])
    return [FENCE, *lines, FENCE, f"기호: {legend}"]


def _hours(minutes: int) -> str:
    h = minutes / 60
    return str(int(h)) if h == int(h) else f"{h:.1f}"


def _totals(problem: Problem, roster: Roster, by_shift: bool) -> list[str]:
    head = ["이름", "근무일", *(["시간"] if problem.use_hours else []), "주말"]
    if by_shift:
        head += [_t(s.name) for s in problem.shifts]
    lines = ["| " + " | ".join(head) + " |", "| " + " | ".join(["---"] * len(head)) + " |"]
    for person in problem.staff:
        counts = {s.name: 0 for s in problem.shifts}
        worked, weekend, minutes = set(), 0, 0
        for day in problem.days:
            for s in problem.shifts:
                if person in _members(roster, day.index, s.name):
                    counts[s.name] += 1
                    minutes += s.minutes or 0
                    if day.index not in worked and day.weekday >= 5:
                        weekend += 1
                    worked.add(day.index)
        row = [_t(person), str(len(worked)), *([_hours(minutes)] if problem.use_hours else []), str(weekend)]
        if by_shift:
            row += [str(counts[s.name]) for s in problem.shifts]
        lines.append("| " + " | ".join(row) + " |")
    return lines


def _rule_checks(checks: list[Check], compact: bool) -> list[str]:
    rules = checks[2:]
    if not rules:
        return ["- 없음"]
    kept = sum(1 for c in rules if c.ok)
    shown = [c for c in rules if not c.ok] if compact else rules
    lines = []
    if shown:
        lines += ["| 조건 | 결과 |", "| --- | --- |"]
        lines += [f"| {_t(c.text)} | {'지킴' if c.ok else f'못 지킴 ({_t(c.where)})'} |" for c in shown]
    if compact:
        lines.append(f"- 지킨 조건 {kept}개")
    return lines


def _shortage_lines(problem: Problem, shorts: list[Shortage], reasons: bool) -> list[str]:
    lines = []
    for sh in shorts:
        why = f" ({', '.join(_t(r) for r in sh.reasons)})" if sh.reasons and reasons else ""
        lines.append(f"- {_day_label(problem, sh.day)} {_t(sh.shift)}: {sh.need}명 필요, {sh.got}명 배치{why}")
    return lines


def _shortage_line(problem: Problem, shorts: list[Shortage], person_rows: bool) -> list[str]:
    """빈 칸 전체를 한 줄로. 사람 행 표에는 빈 칸이 보이지 않으므로 칸을 적는다."""
    if not shorts:
        return []
    head = f"- 빈 칸 {sum(sh.need - sh.got for sh in shorts)}개"
    if not person_rows:
        return [f"{head}: 근무표에 「(n명 부족)」으로 표시"]
    slots = [f"{problem.days[sh.day].date.month}/{problem.days[sh.day].date.day} {_t(sh.shift)} {sh.need - sh.got}"
             for sh in shorts]
    rest = f" 외 {len(slots) - MAX_EMPTY}곳" if len(slots) > MAX_EMPTY else ""
    return [f"{head}: {', '.join(slots[:MAX_EMPTY])}{rest}"]


def _dropped_lines(problem: Problem, short: bool) -> list[str]:
    if not problem.dropped:
        return ["- 없음"]
    if not short:
        return [f"- 「{_t(d.text)}」: {_t(d.reason)}" for d in problem.dropped]
    cut = lambda t: t if len(t) <= CUT else t[:CUT] + "…"
    lines = [f"- 「{cut(_t(d.text))}」: {_t(d.reason)}" for d in problem.dropped[:MAX_DROPPED]]
    if len(problem.dropped) > MAX_DROPPED:
        lines.append(f"- 그 밖에 {len(problem.dropped) - MAX_DROPPED}개")
    return lines


def _summary(problem: Problem, roster: Roster, checks: list[Check]) -> str:
    slots = sum(problem.need.values())
    filled = sum(len(_members(roster, d.index, s.name)) for d in problem.days for s in problem.shifts)
    rules = checks[2:]
    tail = (f"조건 {len(rules)}개 중 {sum(1 for c in rules if c.ok)}개를 지켰습니다."
            if rules else "조건은 없습니다.")
    return f"**요약**: 직원 {len(problem.staff)}명. 근무 칸 {slots}개 중 {filled}개를 채웠습니다. {tail}"


def _build(problem: Problem, roster: Roster, checks: list[Check], shorts: list[Shortage], level: int) -> str:
    """level 0 은 줄이지 않은 글. 1부터 한 단계씩 더 줄인다:
    5절 둘째 문장만, 3절 못 지킴만, 2절 근무 종류 열 삭제, 빈 칸 이유 삭제, 빈 칸 한 줄, 4절 자르기, 2절 생략."""
    person_rows = len(problem.days) > 14
    roster_lines = _person_rows(problem, roster) if person_rows else _date_rows(problem, roster)
    if level >= 5:
        shortage = _shortage_line(problem, shorts, person_rows)
    else:
        shortage = _shortage_lines(problem, shorts, reasons=level < 4)
    totals = (["- 줄임 (근무표가 길어서 생략)"] if level >= 7
              else _totals(problem, roster, by_shift=level < 3))
    parts = [
        [_title(problem)],
        [_summary(problem, roster, checks)],
        ["## 1. 근무표", *roster_lines],
        ["## 2. 사람별 합계", *totals],
        ["## 3. 조건 점검", *_rule_checks(checks, compact=level >= 2),
         *(["", "빈 칸과 이유:", *shortage] if shortage else [])],
        ["## 4. 반영하지 못한 조건", *_dropped_lines(problem, short=level >= 6)],
        ["## 5. 기준", *(BASIS[1:] if level >= 1 else BASIS)],
    ]
    return "\n\n".join("\n".join(p) for p in parts)


def render(problem: Problem, roster: Roster, checks: list[Check], shorts: list[Shortage]) -> str:
    broken = [c for c in checks if c.hard and not c.ok]
    if broken:
        lines = ["지켜야 하는 조건을 어기는 배치가 나와 근무표를 내지 않습니다.",
                 *(f"- {_t(c.text)}: {_t(c.where)}" for c in broken)]
        return render_notice(Notice("error", tuple(lines)))
    for level in range(LEVELS):
        text = _clean(_build(problem, roster, checks, shorts, level))
        if len(text) <= MAX_REPORT:
            return text
    return _clean(_split_notice(problem))
