"""네 단계(정리, 풀이, 검사, 보고)를 잇는 함수."""
from __future__ import annotations

import datetime
from zoneinfo import ZoneInfo

from .check import check, shortages
from .model import Notice
from .normalize import normalize
from .report import render, render_notice
from .solve import solve

ERROR_LINE = "입력을 처리하지 못했습니다. 직원, 근무 시간대, 기간, 조건을 확인해 주십시오."


def make_roster_text(args: dict, today: datetime.date | None = None) -> str:
    """도구 인자로 완성된 보고서 글을 만든다. 예외를 내지 않는다."""
    try:
        today = today or datetime.datetime.now(ZoneInfo("Asia/Seoul")).date()
        problem = normalize(args, today)
        if isinstance(problem, Notice):
            return render_notice(problem)
        roster = solve(problem)
        return render(problem, roster, check(problem, roster), shortages(problem, roster))
    except Exception:
        return render_notice(Notice("error", (ERROR_LINE,)))
