"""임시 core: 받은 값을 정리해 표준 형태 줄 글로 돌려준다. Task 7 이 진짜 흐름으로 바꾼다."""
from __future__ import annotations

import datetime
import time
from zoneinfo import ZoneInfo

from .model import Notice, Problem
from .normalize import normalize


def _hhmm(minutes: int | None) -> str:
    return "" if minutes is None else f"{minutes // 60:02d}:{minutes % 60:02d}"


def dump(problem: Problem | Notice) -> str:
    if isinstance(problem, Notice):
        return "\n".join([f"NOTICE={problem.kind}", *problem.lines])
    lines = ["STAFF=" + ", ".join(problem.staff)]
    for s in problem.shifts:
        lines.append(f"SHIFT={s.name}|{_hhmm(s.start)}|{_hhmm(s.end)}|{s.need}")
    first, last = problem.days[0], problem.days[-1]
    if first.date is None:
        lines.append(f"DAYS=월~일 {len(problem.days)}")
    else:
        lines.append(f"DAYS={first.date.isoformat()}~{last.date.isoformat()} {len(problem.days)}")
    lines += [f"RULE={r.text}" for r in problem.rules]
    lines += [f"DROPPED={d.text} ({d.reason})" for d in problem.dropped]
    return "\n".join(lines)


def _pad(text: str, n: int) -> str:
    end = "END-OF-PAD"
    out = text + "\n"
    rest = n - len(out) - len(end)
    i = 0
    while rest >= 10:
        i += 1
        out += f"{i:05d}....\n"
        rest -= 10
    if rest > 0:
        out += "." * (rest - 1) + "\n"
    return out + end


def make_roster_text(args: dict, today: datetime.date | None = None) -> str:
    today = today or datetime.datetime.now(ZoneInfo("Asia/Seoul")).date()
    pad = None
    sleep = 0.0
    staff = []
    for name in args.get("staff") or []:
        if isinstance(name, str) and name.startswith("__pad:"):
            pad = int(name[6:])
        elif isinstance(name, str) and name.startswith("__sleep:"):
            sleep = float(name[8:])
        else:
            staff.append(name)
    text = dump(normalize({**args, "staff": staff}, today))
    if sleep:
        time.sleep(sleep)
    return _pad(text, pad) if pad else text
