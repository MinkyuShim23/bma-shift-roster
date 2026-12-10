import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shift_roster.check import check, hard_violations, shortages
from shift_roster.normalize import normalize

TODAY = datetime.date(2026, 12, 10)
SHIFTS = [
    {"name": "오전", "start": "07:00", "end": "15:00", "need": 1},
    {"name": "오후", "start": "15:00", "end": "23:00", "need": 1},
]


def rule(kind, **kw):
    base = {"kind": kind, "who": [], "shift": [], "weekdays": [], "dates": [], "value": None,
            "strict": False, "partners": []}
    return {**base, **kw}


def prob(rules, staff=("민수", "지영", "서준"), shifts=SHIFTS, start="2026-12-14", end="2026-12-20"):
    p = normalize({"staff": list(staff), "shifts": shifts, "period_start": start, "period_end": end,
                   "rules": rules, "other_requests": []}, TODAY)
    assert not hasattr(p, "kind"), p
    return p


def one(cs, text):
    (c,) = [c for c in cs if c.text == text]
    return c


def test_default_rule_two_shifts_one_day():
    p = prob([])
    c = check(p, {(0, "오전"): ("민수",), (0, "오후"): ("민수",)})[0]
    assert c.text == "한 사람은 하루에 한 근무" and c.ok is False and c.hard and c.where == "민수 12/14"
    assert check(p, {(0, "오전"): ("민수",), (0, "오후"): ("지영",)})[0].ok is True


def test_over_need_is_hard_violation():
    p = prob([])
    c = check(p, {(1, "오전"): ("민수", "지영")})[1]
    assert c.text == "한 칸의 인원은 필요 인원 이하" and c.ok is False and c.hard
    assert c.where == "12/15 오전: 2명 (필요 1명)"
    assert check(p, {(1, "오전"): ("민수",)})[1].ok is True


def test_unavailable():
    p = prob([rule("unavailable", who=["민수"], weekdays=["화", "목"])])
    t = p.rules[0].text
    assert one(check(p, {(0, "오전"): ("민수",)}), t).ok is True
    c = one(check(p, {(1, "오후"): ("민수",)}), t)
    assert c.ok is False and c.hard and c.where == "민수 12/15 오후"


def test_only_shift():
    p = prob([rule("only_shift", who=["민수"], shift=["오전"])])
    t = p.rules[0].text
    assert one(check(p, {(0, "오전"): ("민수",)}), t).ok is True
    assert one(check(p, {(2, "오후"): ("민수",)}), t).where == "민수 12/16 오후"


def test_max_days_week():
    p = prob([rule("max_days_week", who=["민수"], value=2)])
    t = p.rules[0].text
    ok = {(d, "오전"): ("민수",) for d in (0, 1)}
    assert one(check(p, ok), t).ok is True
    bad = {(d, "오전"): ("민수",) for d in (0, 1, 2)}
    c = one(check(p, bad), t)
    assert c.ok is False and c.where == "민수 12/14 주: 3일"


def test_max_hours_week_counts_calendar_week():
    # 12/17(목)~12/23(수): 두 주에 걸친다
    p = prob([rule("max_hours_week", who=["민수"], value=32)], start="2026-12-17", end="2026-12-23")
    t = p.rules[0].text
    r = {(d, "오전"): ("민수",) for d in range(7)}  # 7일 8시간
    assert one(check(p, r), t).ok is True  # 목~일 32시간, 월~수 24시간
    r[(7 - 1, "오후")] = ()
    p2 = prob([rule("max_hours_week", who=["민수"], value=24)], start="2026-12-17", end="2026-12-23")
    c = one(check(p2, r), p2.rules[0].text)
    assert c.ok is False and c.where == "민수 12/17 주: 32시간"


def test_strict_less_than():
    p = prob([rule("max_hours_week", who=["전원"], value=15, strict=True)],
             shifts=[{"name": "오전", "start": "10:00", "end": "13:00", "need": 1}])
    t = "모두: 한 주(월-일) 15시간 미만"
    assert one(check(p, {}), t).ok is True
    r = {(d, "오전"): ("민수",) for d in range(5)}
    c = one(check(p, r), t)
    assert c.ok is False and c.where == "민수 12/14 주: 15시간"
    r.pop((4, "오전"))
    assert one(check(p, r), t).ok is True


def test_max_consecutive():
    p = prob([rule("max_consecutive", who=["민수"], value=2)])
    t = p.rules[0].text
    assert one(check(p, {(d, "오전"): ("민수",) for d in (0, 1, 3, 4)}), t).ok is True
    c = one(check(p, {(d, "오전"): ("민수",) for d in (2, 3, 4, 5)}), t)
    assert c.ok is False and c.where == "민수 12/16-12/19: 4일"


def test_max_consecutive_named_shift_everyone():
    p = prob([rule("max_consecutive", shift=["오후"], value=1)])
    t = p.rules[0].text
    # 오전 → 오후 → 오후 : 오후 연속 2일
    assert one(check(p, {(0, "오후"): ("지영",), (1, "오전"): ("지영",), (2, "오후"): ("지영",)}), t).ok is True
    c = one(check(p, {(0, "오후"): ("지영",), (1, "오후"): ("지영",)}), t)
    assert c.ok is False and c.where == "지영 12/14-12/15: 2일"


def test_no_sequence_where():
    p = prob([rule("no_sequence", shift=["오후", "오전"])])
    t = p.rules[0].text
    assert one(check(p, {(0, "오전"): ("서준",), (1, "오후"): ("서준",)}), t).ok is True
    r = {(1, "오후"): ("지영", "서준"), (2, "오전"): ("서준",)}
    assert one(check(p, r), t).where == "서준 12/15 오후 → 12/16 오전"


def test_apart():
    p = prob([rule("apart", who=["지영", "서준"])])
    t = p.rules[0].text
    assert one(check(p, {(0, "오전"): ("지영",), (0, "오후"): ("서준",)}), t).ok is True
    assert one(check(p, {(0, "오후"): ("지영", "서준")}), t).where == "서준·지영 12/14 오후"


def test_needs_partner():
    p = prob([rule("needs_partner", who=["민수"], partners=["지영"])])
    t = p.rules[0].text
    assert one(check(p, {(0, "오전"): ("민수", "지영")}), t).ok is True
    assert one(check(p, {(0, "오전"): ("민수", "서준")}), t).where == "민수 12/14 오전"


def test_need_rule_is_soft():
    p = prob([rule("need", shift=["오후"], weekdays=["토", "일"], value=2)])
    t = p.rules[0].text
    r = {(5, "오후"): ("민수", "지영"), (6, "오후"): ("민수", "지영")}
    assert one(check(p, r), t).ok is True
    c = one(check(p, {(5, "오후"): ("민수", "지영"), (6, "오후"): ("민수",)}), t)
    assert c.ok is False and c.hard is False and c.where == "12/20 오후: 1명 (필요 2명)"


def test_fixed_unmet_is_soft():
    p = prob([rule("fixed", who=["지영"], shift=["오후"], weekdays=["토"])])
    t = p.rules[0].text
    assert one(check(p, {(5, "오후"): ("지영",)}), t).ok is True
    c = one(check(p, {}), t)
    assert c.ok is False and c.hard is False and c.where == "지영 12/19 오후"


def test_order_and_hard_violations():
    p = prob([rule("unavailable", who=["민수"], weekdays=["월"]), rule("fixed", who=["지영"], shift=["오후"], weekdays=["토"])])
    cs = check(p, {(0, "오전"): ("민수",)})
    assert [c.text for c in cs][:2] == ["한 사람은 하루에 한 근무", "한 칸의 인원은 필요 인원 이하"]
    assert [c.text for c in cs][2:] == [r.text for r in p.rules]
    assert [c.text for c in hard_violations(p, {(0, "오전"): ("민수",)})] == ["민수: 월 근무 불가"]


def test_dateless_week_labels():
    p = prob([rule("max_days_week", who=["민수"], value=1)], start=None, end=None)
    c = one(check(p, {(0, "오전"): ("민수",), (3, "오전"): ("민수",)}), p.rules[0].text)
    assert c.where == "민수 월 주: 2일"


def test_shortage_reasons():
    p = prob([rule("unavailable", who=["민수"], weekdays=["화", "목"]),
              rule("max_hours_week", who=["지영"], value=16)],
             staff=("민수", "하은", "지영"),
             shifts=[{"name": "오전", "start": "07:00", "end": "15:00", "need": 2},
                     {"name": "오후", "start": "15:00", "end": "23:00", "need": 1}])
    r = {(1, "오전"): ("지영",), (1, "오후"): ("하은",), (4, "오전"): ("지영",)}
    # 12/15 오전: 민수 불가, 하은은 같은 날 오후, 지영은 이미 그 칸에 있다
    s = [x for x in shortages(p, r) if (x.day, x.shift) == (1, "오전")][0]
    assert (s.need, s.got) == (2, 1)
    assert s.reasons == ("민수: 화·목 근무 불가", "하은: 같은 날 다른 근무")


def test_shortage_order_and_hours_reason():
    p = prob([rule("max_hours_week", who=["지영"], value=16)], staff=("민수", "지영"),
             shifts=[{"name": "오전", "start": "07:00", "end": "15:00", "need": 1},
                     {"name": "오후", "start": "15:00", "end": "23:00", "need": 1}])
    r = {(0, "오전"): ("지영",), (1, "오전"): ("지영",), (4, "오전"): ("민수",)}
    r[(2, "오후")] = ("민수",)
    s = shortages(p, r)
    assert [(x.day, x.shift) for x in s][:3] == [(0, "오후"), (1, "오후"), (2, "오전")]
    assert s[2].reasons == ("민수: 같은 날 다른 근무", "지영: 한 주(월-일) 16시간까지")


def test_shortage_skips_person_who_breaks_nothing():
    p = prob([], staff=("민수", "지영"))
    s = shortages(p, {})[0]
    assert s.reasons == ()


def test_apart_reason_names_partner_with_josa():
    two = [{"name": "오전", "start": "07:00", "end": "15:00", "need": 2}, SHIFTS[1]]
    p = prob([rule("apart", who=["서준", "도윤"])], staff=("민수", "서준", "도윤", "하은"), shifts=two)
    for placed, other in (("도윤", "서준"), ("서준", "도윤")):
        s = [x for x in shortages(p, {(0, "오전"): (placed,)}) if (x.day, x.shift) == (0, "오전")][0]
        assert f"{other}: {placed}과 같은 근무에 넣지 않음" in s.reasons


def test_apart_josa_wa_after_vowel_name():
    p = prob([rule("apart", who=["지수", "민수"])], staff=("지수", "민수", "하은"),
             shifts=[{"name": "오전", "start": "07:00", "end": "15:00", "need": 2}, SHIFTS[1]])
    s = [x for x in shortages(p, {(0, "오전"): ("지수",)}) if (x.day, x.shift) == (0, "오전")][0]
    assert "민수: 지수와 같은 근무에 넣지 않음" in s.reasons


def test_shortages_skip_person_when_first_violation_is_not_a_rule():
    p = prob([])
    r = {(0, "오전"): ("민수", "지영")}  # 이미 필요 인원 초과
    s = shortages(p, r)  # 예외 없이 끝난다
    assert all(isinstance(x.reasons, tuple) for x in s)

def test_shortage_reason_prefers_unavailable_over_cap():
    p = prob([rule("unavailable", who=["정우"], weekdays=["수"]), rule("max_days_week", who=["전원"], value=5)],
             staff=("정우", "수아", "태민"),
             shifts=[{"name": "점심", "start": "10:00", "end": "15:00", "need": 1},
                     {"name": "저녁", "start": "16:00", "end": "22:00", "need": 2}])
    r = {(d, "점심"): ("정우",) for d in (0, 1, 3, 4, 5)}
    s = [x for x in shortages(p, r) if (x.day, x.shift) == (2, "저녁")][0]
    assert "정우: 수 근무 불가" in s.reasons

def test_need_rule_ignores_cells_taken_by_more_specific_rule():
    p = prob([rule("need", weekdays=["평일"], value=2), rule("need", dates=["2026-12-25"], value=3)],
             staff=("가", "나", "다", "라"), shifts=SHIFTS[:1], start="2026-12-21", end="2026-12-27")
    roster = {(d, "오전"): ("가", "나") for d in range(5)}
    roster.update({(5, "오전"): ("다",), (6, "오전"): ("라",)})
    cs = check(p, roster)
    weekday, day = one(cs, "월·화·수·목·금: 2명"), one(cs, "12/25: 3명")
    assert weekday.ok and weekday.where == ""
    assert not day.ok and day.where == "12/25 오전: 2명 (필요 3명)"
    roster[(3, "오전")] = ("가",)
    weekday = one(check(p, roster), "월·화·수·목·금: 2명")
    assert not weekday.ok and weekday.where == "12/24 오전: 1명 (필요 2명)"


def test_need_rule_fully_covered_by_other_rule_is_kept():
    p = prob([rule("need", weekdays=["금"], value=2), rule("need", dates=["2026-12-25"], value=0)],
             staff=("가", "나", "다"), shifts=SHIFTS[:1], start="2026-12-21", end="2026-12-27")
    c = one(check(p, {(4, "오전"): ("가",)}), "금: 2명")
    assert c.ok and c.where == ""
