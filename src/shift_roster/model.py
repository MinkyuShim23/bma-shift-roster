"""표준 형태의 자료형과 상수."""
from __future__ import annotations

import datetime
from dataclasses import dataclass

WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"]  # 0=월
MIN_STAFF, MAX_STAFF, MAX_SHIFTS, MAX_DAYS, MAX_REPORT = 2, 12, 4, 31, 1900
HARD_KINDS = (
    "unavailable", "only_shift", "max_days_week", "max_hours_week",
    "max_consecutive", "no_sequence", "apart", "needs_partner",
)
SOFT_KINDS = ("need", "fixed")


@dataclass(frozen=True)
class Shift:
    name: str
    start: int | None  # 분
    end: int | None  # 분. end <= start 면 다음 날로 넘어간다
    need: int

    @property
    def minutes(self) -> int | None:
        if self.start is None or self.end is None:
            return None
        return (self.end - self.start) % 1440 or 1440


@dataclass(frozen=True)
class Day:
    index: int
    date: datetime.date | None  # 날짜 없는 1주는 None
    weekday: int


@dataclass(frozen=True)
class Rule:
    kind: str
    who: tuple[str, ...]
    shifts: tuple[str, ...]
    weekdays: tuple[int, ...]
    dates: tuple[datetime.date, ...]
    value: int | None
    strict: bool
    partners: tuple[str, ...]
    text: str  # 점검표에 쓰는 문장. 코드가 만든다


@dataclass(frozen=True)
class Dropped:
    text: str
    reason: str


@dataclass(frozen=True)
class Problem:
    staff: tuple[str, ...]  # 입력 순서 (표시용)
    shifts: tuple[Shift, ...]
    days: tuple[Day, ...]
    need: dict[tuple[int, str], int]  # (날 index, 근무 이름) -> 필요 인원
    rules: tuple[Rule, ...]  # 중복 제거, 정렬됨
    dropped: tuple[Dropped, ...]
    use_hours: bool


@dataclass(frozen=True)
class Notice:
    kind: str  # "usage" | "range" | "error"
    lines: tuple[str, ...]


Roster = dict[tuple[int, str], tuple[str, ...]]  # (날 index, 근무 이름) -> 이름들


@dataclass(frozen=True)
class Check:
    text: str
    ok: bool
    where: str
    hard: bool


@dataclass(frozen=True)
class Shortage:
    day: int
    shift: str
    need: int
    got: int
    reasons: tuple[str, ...]

