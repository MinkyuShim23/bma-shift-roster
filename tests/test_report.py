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
    assert re.search(r"^[오마－]{6} [오마－]{7} [오마－]{2} 민수$", out, re.M) and "기호: 오=오픈, 마=마감, －=쉼" in out
    assert "１２３４５６ ７８９０１２３ ４５ 날짜\n화수목금토일 월화수목금토일 월화 요일\n" in out
    assert out.count("```") == 2
    assert "| 날짜 |" not in out


def test_person_rows_pad_names_with_fullwidth_space():
    p = prob([], staff=("김민수", "지영"), start="2026-12-01", end="2026-12-15")
    out = full(p, {(d, "오픈"): ("김민수",) for d in range(15)})
    assert re.search(r"^오{6} 오{7} 오{2} 김민수$", out, re.M)
    assert re.search(r"^－{6} －{7} －{2} 지영$", out, re.M)
    assert "\u3000" not in out


def test_shift_symbols_fall_back_to_digits():
    shifts = [{"name": "오전", "start": "07:00", "end": "15:00", "need": 1},
              {"name": "오후", "start": "15:00", "end": "23:00", "need": 1}]
    p = _p15(shifts)
    out = full(p, _r15(p, ("오전", "오후")))
    assert "기호: １=오전, ２=오후, －=쉼" in out
    assert re.search(r"^[１２－]{6} [１２－]{7} [１２－]{2} 민수$", out, re.M)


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
    # 값을 사람마다 달리한다. 값이 같으면 정리 단계가 대상을 합쳐 조건 1개가 된다
    rules = [rule("max_days_week", who=[n], value=7 + i) for i, n in enumerate(NAMES)]
    rules += [rule("max_consecutive", who=[n], value=31 + i) for i, n in enumerate(NAMES[:8])]
    p = prob(rules, staff=NAMES, shifts=shifts, start="2026-12-01", end="2026-12-31",
             other=[f"사용자가 적은 길고 긴 요청 문장 번호 {i}번 입니다" for i in range(n_dropped)])
    roster = {}
    for d in range(len(p.days)):
        for k, s in enumerate(p.shifts):
            roster[(d, s.name)] = tuple(NAMES[(d * 8 + k * 2 + j) % 12] for j in range(2))
    return p, roster


LONG = "주말에는 가능하면 오후 근무를 덜 넣고 평일 오전 위주로 넣어 주세요"


def _shrink_case():
    p = prob([rule("need", shift=["마감"], weekdays=["화", "수"], value=2),
              rule("unavailable", who=["지영"], weekdays=["수"], shift=["마감"])],
             start="2026-12-15", end="2026-12-16", other=[f"{i}번 {LONG}" for i in range(6)])
    r = {(0, "오픈"): ("서준",), (0, "마감"): ("지영",), (1, "오픈"): ("민수",), (1, "마감"): ("서준",)}
    return p, r


def test_shrinks_in_order(monkeypatch):
    p, r = _shrink_case()
    monkeypatch.setattr(report, "MAX_REPORT", 10_000)
    out = full(p, r)
    assert "고르게 나눴습니다" in out

    def step(text):
        monkeypatch.setattr(report, "MAX_REPORT", len(text) - 1)
        return full(p, r)

    s1 = step(out)
    assert "고르게 나눴습니다" not in s1 and "근로시간과 수당" in s1 and "| 지킴 |" in s1
    s2 = step(s1)
    assert "- 지킨 조건 1개" in s2 and "| 지킴 |" not in s2 and "| 주말 | 오픈 | 마감 |" in s2
    s3 = step(s2)
    assert "| 이름 | 근무일 | 시간 | 주말 |\n" in s3 and "| 주말 | 오픈 |" not in s3
    assert "1명 배치 (민수: 같은 날 다른 근무" in s3
    s4 = step(s3)
    assert "빈 칸과 이유:\n- 12/15(화) 마감: 2명 필요, 1명 배치\n- 12/16(수) 마감: 2명 필요, 1명 배치\n" in s4
    s5 = step(s4)
    assert "빈 칸과 이유:\n- 빈 칸 2개: 근무표에 「(n명 부족)」으로 표시\n" in s5 and "2명 필요" not in s5
    assert f"- 「0번 {LONG}」: 이 도구가 다루지 않는 조건입니다" in s5
    s6 = step(s5)
    assert f"- 「0번 {LONG[:27]}…」: 이 도구가 다루지 않는 조건입니다" in s6
    assert "- 「4번 " in s6 and "- 「5번 " not in s6 and s6.endswith("- 그 밖에 1개\n\n## 5. 기준\n" + report.BASIS[1])
    assert "## 2. 사람별 합계\n| 이름 |" in s6
    s7 = step(s6)
    assert "## 2. 사람별 합계\n- 줄임 (근무표가 길어서 생략)\n\n## 3." in s7 and "| 이름 |" not in s7
    s8 = step(s7)
    assert s8 == ("# 근무표를 나눠서 만들어야 합니다\n\n결과가 길어 한 번에 보여 드릴 수 없습니다 (2일, 직원 3명). "
                  "직원 수나 근무 수를 줄여 다시 요청해 주십시오.")


def test_person_rows_list_empty_slots_in_one_line():
    p = _p15()
    shorts = shortages(p, {})
    out = report._build(p, {}, check(p, {}), shorts, 5)
    head = ", ".join(f"12/{d} {n} 1" for d in range(1, 6) for n in ("오픈", "마감"))
    assert f"빈 칸과 이유:\n- 빈 칸 30개: {head} 외 20곳\n" in out


def test_short_week_overload_still_gives_roster():
    from shift_roster.core import make_roster_text
    out = make_roster_text({
        "staff": ["민수", "지영", "서준", "하은", "도윤"],
        "shifts": [{"name": "오픈", "start": "07:00", "end": "15:00", "need": 2},
                   {"name": "마감", "start": "15:00", "end": "23:00", "need": 2}],
        "period_start": "2026-12-14", "period_end": "2026-12-20",
        "rules": [rule("max_days_week", who=["전원"], value=3), rule("unavailable", who=["민수"], weekdays=["화", "목"])],
    }, TODAY)
    assert out.startswith("# 근무표: 2026-12-14(월)부터") and len(out) <= MAX_REPORT, out


def test_many_other_requests_still_give_roster():
    p = prob([], other=[f"직원 {i}번은 가능하면 주말에 덜 넣고 평일 오전 위주로 넣되 한 달에 두 번은 금요일 저녁도 가능하게 해 주세요"
                        for i in range(25)], start="2026-12-14", end="2026-12-20")
    out = full(p, {})
    assert out.startswith("# 근무표: 2026-12-14(월)부터") and "- 그 밖에 20개" in out


TWELVE = ("김하나", "이두리", "박세나", "최네모", "정다온", "강여름", "조일곱", "윤여덟", "한아홉", "서열", "문열하나", "오열둘")


def test_twelve_staff_two_weeks_four_shifts_fits():
    shifts = [{"name": n, "start": a, "end": b, "need": 3}
              for n, a, b in [("오전", "06:00", "12:00"), ("오후", "12:00", "18:00"),
                              ("저녁", "18:00", "24:00"), ("심야", "00:00", "06:00")]]
    p = prob([rule("max_days_week", who=["전원"], value=7)], staff=TWELVE, shifts=shifts,
             start="2026-12-14", end="2026-12-27")
    roster = {(d, s.name): tuple(TWELVE[(d * 3 + k * 3 + j) % 12] for j in range(3))
              for d in range(14) for k, s in enumerate(p.shifts)}
    out = full(p, roster)
    assert out.startswith("# 근무표: 2026-12-14(월)부터") and len(out) <= MAX_REPORT
    assert "| 날짜 | 오전 06-12 | 오후 12-18 | 저녁 18-24 | 심야 00-06 |" in out


def test_shift_ending_at_midnight_header():
    shifts = [{"name": "오픈", "start": "07:00", "end": "15:00", "need": 1},
              {"name": "마감", "start": "15:00", "end": "24:00", "need": 1},
              {"name": "야간", "start": "23:30", "end": "00:00", "need": 1}]
    out = full(prob([], shifts=shifts), {})
    assert "| 날짜 | 오픈 07-15 | 마감 15-24 | 야간 23:30-24:00 |" in out


def test_large_case_shrinks_to_fit():
    p, r = _long_case()
    out = full(p, r)
    assert out.startswith("# 근무표: 2026-12-01(화)부터 12-31(목)까지")
    assert len(out) <= MAX_REPORT
    assert "- 지킨 조건 20개" in out


def test_too_long_case_gets_split_notice(monkeypatch):
    monkeypatch.setattr(report, "MAX_REPORT", 300)
    p, r = _long_case(n_dropped=40)
    out = full(p, r)
    assert out == ("# 근무표를 나눠서 만들어야 합니다\n\n결과가 길어 한 번에 보여 드릴 수 없습니다 (31일, 직원 12명). "
                   "기간을 둘로 나누어 두 번 요청해 주십시오.")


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


def test_person_rows_header_for_31_days_from_friday():
    p = prob([], staff=("김하나", "이둘"), start="2027-01-01", end="2027-01-31")
    out = full(p, {(d, "오픈"): ("김하나",) for d in range(31)})
    assert ("１２３ ４５６７８９０ １２３４５６７ ８９０１２３４ ５６７８９０１ 날짜\n"
            "금토일 월화수목금토일 월화수목금토일 월화수목금토일 월화수목금토일 요일\n") in out
    row = re.search(r"^(.*) 김하나$", out, re.M).group(1)
    assert [len(g) for g in row.split(" ")] == [3, 7, 7, 7, 7]
    assert len(row.replace(" ", "")) == 31


def test_person_rows_have_no_padding_or_long_repeats_for_any_name_length():
    names = ("이둘", "김하나다라", "가나다라마바사아자")
    p = prob([], staff=names, start="2027-01-01", end="2027-01-31")
    out = full(p, {(d, "오픈"): (names[d % 3],) for d in range(31)})
    assert "\u3000" not in out and "  " not in out
    block = out.split(chr(96) * 3)[1]
    assert not re.search(r"(.)\1{7}", block)
    lines = block.strip("\n").split("\n")
    assert len(lines) == 5
    for line, name in zip(lines[2:], names):
        assert line.endswith(" " + name)
        assert len(line[: -len(name) - 1].replace(" ", "")) == 31
