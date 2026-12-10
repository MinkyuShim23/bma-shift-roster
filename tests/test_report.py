import datetime
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shift_roster import report
from shift_roster.check import check, shortages
from shift_roster.model import MAX_REPORT, Notice
from shift_roster.normalize import normalize
from shift_roster.report import USAGE, render, render_notice

TODAY = datetime.date(2026, 12, 10)
SHIFTS = [
    {"name": "오픈", "start": "07:00", "end": "15:00", "need": 1},
    {"name": "마감", "start": "15:00", "end": "23:00", "need": 1},
]


def rule(kind, **kw):
    base = {"kind": kind, "who": [], "shift": [], "weekdays": [], "dates": [], "value": None,
            "strict": False, "partners": []}
    return {**base, **kw}


def prob(rules=(), staff=("민수", "지영", "서준"), shifts=SHIFTS, start="2026-12-14", end="2026-12-15",
         other=()):
    p = normalize({"staff": list(staff), "shifts": shifts, "period_start": start, "period_end": end,
                   "rules": list(rules), "other_requests": list(other)}, TODAY)
    assert not hasattr(p, "kind"), p
    return p


def full(p, roster):
    return render(p, roster, check(p, roster), shortages(p, roster))


EXPECTED_SHORT = """# 근무표: 2026-12-14(월)부터 12-15(화)까지

**요약**: 직원 3명. 근무 칸 4개 중 4개를 채웠습니다. 조건 1개 중 1개를 지켰습니다.

## 1. 근무표
| 날짜 | 오픈 07-15 | 마감 15-23 |
| --- | --- | --- |
| 12/14(월) | 민수 | 지영 |
| 12/15(화) | 서준 | 지영 |

## 2. 사람별 합계
| 이름 | 근무일 | 시간 | 주말 | 오픈 | 마감 |
| --- | --- | --- | --- | --- | --- |
| 민수 | 1 | 8 | 0 | 1 | 0 |
| 지영 | 2 | 16 | 0 | 0 | 2 |
| 서준 | 1 | 8 | 0 | 1 | 0 |

## 3. 조건 점검
| 조건 | 결과 |
| --- | --- |
| 민수: 화 근무 불가 | 지킴 |

## 4. 반영하지 못한 조건
- 없음

## 5. 기준
- 한 사람은 하루에 한 근무만 합니다. 근무량, 주말 근무, 근무 종류를 고르게 나눴습니다.
- 이 표는 입력한 조건만 반영합니다. 근로시간과 수당에 관한 판단은 하지 않습니다."""

R_SHORT = {(0, "오픈"): ("민수",), (0, "마감"): ("지영",), (1, "오픈"): ("서준",), (1, "마감"): ("지영",)}
P_SHORT_RULES = [rule("unavailable", who=["민수"], weekdays=["화"])]


def test_date_rows_format_exact():
    assert full(prob(P_SHORT_RULES), R_SHORT) == EXPECTED_SHORT


def _p15(shifts=SHIFTS, staff=("민수", "지영", "서준")):
    return prob([], staff=staff, shifts=shifts, start="2026-12-01", end="2026-12-15")


def _r15(p, names=("오픈", "마감")):
    roster = {}
    for d in range(15):
        roster[(d, names[0])] = (p.staff[d % 3],)
        roster[(d, names[1])] = (p.staff[(d + 1) % 3],)
    return roster


def test_person_rows_format_for_15_days_or_more():
    p = _p15()
    out = full(p, _r15(p))
    assert re.search(r"^민수 [오마－]{15}$", out, re.M) and "기호: 오=오픈, 마=마감, －=쉼" in out
    assert "　　 ０００００００００１１１１１１\n　　 １２３４５６７８９０１２３４５\n　　 화수목금토일월화수목금토일월화\n" in out
    assert out.count("```") == 2
    assert "| 날짜 |" not in out


def test_person_rows_pad_names_with_fullwidth_space():
    p = prob([], staff=("김민수", "지영"), start="2026-12-01", end="2026-12-15")
    out = full(p, {(d, "오픈"): ("김민수",) for d in range(15)})
    assert re.search(r"^김민수 오{15}$", out, re.M)
    assert re.search(r"^지영　 －{15}$", out, re.M)
    assert "　　　 ０" in out


def test_shift_symbols_fall_back_to_digits():
    shifts = [{"name": "오전", "start": "07:00", "end": "15:00", "need": 1},
              {"name": "오후", "start": "15:00", "end": "23:00", "need": 1}]
    p = _p15(shifts)
    out = full(p, _r15(p, ("오전", "오후")))
    assert "기호: １=오전, ２=오후, －=쉼" in out
    assert re.search(r"^민수 [１２－]{15}$", out, re.M)


def test_shortage_cell_and_reason_line():
    p = prob([rule("need", shift=["마감"], weekdays=["수"], value=2),
              rule("unavailable", who=["지영"], weekdays=["수"], shift=["마감"])],
             start="2026-12-15", end="2026-12-16")
    r = {(0, "오픈"): ("서준",), (0, "마감"): ("지영",), (1, "오픈"): ("민수",), (1, "마감"): ("서준",)}
    out = full(p, r)
    assert "| 12/16(수) | 민수 | 서준, (1명 부족) |" in out
    assert "- 12/16(수) 마감: 2명 필요, 1명 배치 (민수: 같은 날 다른 근무, 지영: 수 마감 근무 불가)" in out
    assert "| 수 마감: 2명 | 못 지킴 (12/16 마감: 1명 (필요 2명)) |" in out
    assert " |\n\n빈 칸과 이유:\n- 12/16(수) 마감: 2명 필요" in out


def test_shortage_line_without_reasons_has_no_parentheses():
    p = prob([rule("need", shift=["마감"], weekdays=["화"], value=2)])
    out = full(p, {})
    assert "| 12/15(화) | (1명 부족) | (2명 부족) |" in out
    assert "- 12/15(화) 마감: 2명 필요, 0명 배치\n" in out + "\n"


def test_need_zero_cell_is_dash():
    p = prob([rule("need", weekdays=["월"], value=0)])
    out = full(p, {(1, "오픈"): ("민수",), (1, "마감"): ("지영",)})
    assert "| 12/14(월) | - | - |" in out
    assert "근무 칸 2개 중 2개" in out


def test_shift_header_variants_and_no_hours_column():
    shifts = [{"name": "오전", "start": "09:30", "end": "13:00", "need": 1},
              {"name": "대기", "start": None, "end": None, "need": 1}]
    out = full(prob([], shifts=shifts), {})
    assert "| 날짜 | 오전 09:30-13:00 | 대기 |" in out
    assert "| 이름 | 근무일 | 주말 | 오전 | 대기 |" in out


def test_hours_use_one_decimal_when_not_whole():
    shifts = [{"name": "오전", "start": "09:30", "end": "13:00", "need": 1},
              {"name": "오후", "start": "13:00", "end": "17:00", "need": 1}]
    out = full(prob([], shifts=shifts), {(0, "오전"): ("민수",), (0, "오후"): ("지영",)})
    assert "| 민수 | 1 | 3.5 | 0 | 1 | 0 |" in out and "| 지영 | 1 | 4 | 0 | 0 | 1 |" in out


def test_dropped_and_period_hint():
    p = normalize({"staff": ["민수", "지영"], "shifts": SHIFTS, "period_start": None, "period_end": None,
                   "rules": [], "other_requests": ["다음 주"]}, TODAY)
    out = full(p, {})
    assert out.startswith("# 근무표: 1주 (월-일)")
    assert "- 「다음 주」: 기간을 날짜로 적어 주십시오 (예: 2026-12-14부터 2026-12-20까지)" in out
    assert "| 월 | (1명 부족) | (1명 부족) |" in out and "조건은 없습니다." in out
    assert "## 3. 조건 점검\n- 없음" in out


def test_title_across_years():
    p = prob([], start="2026-12-28", end="2027-01-03")
    assert full(p, {}).startswith("# 근무표: 2026-12-28(월)부터 2027-01-03(일)까지")


NAMES = ("가은", "나래", "다솜", "라희", "마루", "바다", "사랑", "아름", "자두", "차돌", "카이", "타리")


def _long_case(n_dropped=0):
    shifts = [{"name": n, "start": s, "end": e, "need": 2}
              for n, s, e in [("오픈", "06:00", "12:00"), ("미들", "12:00", "18:00"),
                              ("마감", "18:00", "23:00"), ("야간", "23:00", "06:00")]]
    rules = [rule("max_days_week", who=[n], value=7) for n in NAMES]
    rules += [rule("max_consecutive", who=[n], value=31) for n in NAMES[:8]]
    p = prob(rules, staff=NAMES, shifts=shifts, start="2026-12-01", end="2026-12-31",
             other=[f"사용자가 적은 길고 긴 요청 문장 번호 {i}번 입니다" for i in range(n_dropped)])
    roster = {}
    for d in range(len(p.days)):
        for k, s in enumerate(p.shifts):
            roster[(d, s.name)] = tuple(NAMES[(d * 8 + k * 2 + j) % 12] for j in range(2))
    return p, roster


def test_shrinks_in_order(monkeypatch):
    p = prob(P_SHORT_RULES)
    monkeypatch.setattr(report, "MAX_REPORT", 10_000)
    base = full(p, R_SHORT)
    monkeypatch.setattr(report, "MAX_REPORT", len(base) - 1)
    s1 = full(p, R_SHORT)
    assert "고르게 나눴습니다" not in s1 and "근로시간과 수당" in s1 and "| 지킴 |" in s1
    monkeypatch.setattr(report, "MAX_REPORT", len(s1) - 1)
    s2 = full(p, R_SHORT)
    assert "- 지킨 조건 1개" in s2 and "| 지킴 |" not in s2 and "| 주말 | 오픈 | 마감 |" in s2
    monkeypatch.setattr(report, "MAX_REPORT", len(s2) - 1)
    s3 = full(p, R_SHORT)
    assert "| 이름 | 근무일 | 시간 | 주말 |\n" in s3 and "| 주말 | 오픈 |" not in s3
    monkeypatch.setattr(report, "MAX_REPORT", len(s3) - 1)
    assert full(p, R_SHORT).startswith("# 근무표를 나눠서 만들어야 합니다")


def test_large_case_shrinks_to_fit():
    p, r = _long_case()
    out = full(p, r)
    assert out.startswith("# 근무표: 2026-12-01(화)부터 12-31(목)까지")
    assert len(out) <= MAX_REPORT
    assert "- 지킨 조건 20개" in out


def test_too_long_case_gets_split_notice():
    p, r = _long_case(n_dropped=40)
    out = full(p, r)
    assert out.startswith("# 근무표를 나눠서 만들어야 합니다")
    assert "31일" in out and "12명" in out and len(out) <= MAX_REPORT


def test_hard_violation_returns_error_notice():
    p = prob([rule("unavailable", who=["민수"], weekdays=["월"])])
    out = full(p, {(0, "오픈"): ("민수",)})
    assert out.startswith("# 근무표를 만들지 못했습니다") and "## 1." not in out


def test_no_legal_words_and_no_tilde():
    out = full(prob([]), {(0, "오픈"): ("민수",)})
    assert not re.search("주휴|최저임금|근로기준법|위법|합법", out)
    assert "~" not in out and "~" not in USAGE


def test_tilde_in_user_text_is_replaced():
    out = full(prob([], other=["월~금 쉬기"]), {})
    assert "~" not in out and "월-금 쉬기" in out


def test_notices():
    assert render_notice(Notice("usage", ("무시",))) == USAGE
    assert USAGE.startswith("# 우리 가게 근무표 사용법")
    assert sum(1 for line in USAGE.split("\n") if line.startswith("예시:")) == 1
    assert "오픈 07시-15시 1명, 마감 15시-23시 2명" in USAGE
    assert render_notice(Notice("range", ("직원은 2명 이상으로 적어 주십시오.", "기간을 적어 주십시오."))) == (
        "# 입력을 확인해 주십시오\n\n- 직원은 2명 이상으로 적어 주십시오.\n- 기간을 적어 주십시오.")
    assert render_notice(Notice("error", ("일시적 오류",))) == "# 근무표를 만들지 못했습니다\n\n일시적 오류"
    assert "~" not in render_notice(Notice("range", ("a~b",)))


def test_user_text_cannot_break_tables_or_bullets():
    p = prob([], staff=("김|민수", "지영", "서준"), shifts=[
        {"name": "오|픈", "start": "07:00", "end": "15:00", "need": 1},
        {"name": "마감", "start": "15:00", "end": "23:00", "need": 1}],
        other=["월요일은\n쉬고  싶어요 | 부탁"])
    out = full(p, {(0, "오|픈"): ("김|민수",)})
    rows = [line for line in out.split("\n") if line.startswith("|")]
    for table in ("| 날짜 |", "| 이름 |"):
        start = next(i for i, line in enumerate(rows) if line.startswith(table))
        cells = rows[start].count(" | ")
        block = [line for line in rows[start:] if line.count(" | ") == cells]
        assert len(block) >= 4 and all(line.endswith(" |") for line in block)
    assert "| 12/14(월) | 김/민수 | (1명 부족) |" in out
    assert "- 「월요일은 쉬고 싶어요 / 부탁」: " in out
    assert "|" not in out.split("## 4.")[1]
