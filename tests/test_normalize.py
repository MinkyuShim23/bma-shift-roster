from datetime import date

import pytest

from shift_roster.normalize import normalize

T = date(2026, 12, 10)


def shift(name, start, end, need):
    return {"name": name, "start": start, "end": end, "need": need}


def rule(kind, **kw):
    return {"kind": kind, **kw}


def base(**kw):  # 직원 민수·지영·서준, 오픈 07:00-15:00 1명 / 마감 15:00-23:00 1명, 2026-12-14~20
    a = {
        "staff": ["민수", "지영", "서준"],
        "shifts": [shift("오픈", "07:00", "15:00", 1), shift("마감", "15:00", "23:00", 1)],
        "period_start": "2026-12-14",
        "period_end": "2026-12-20",
        "rules": [],
        "other_requests": [],
    }
    a.update(kw)
    return a


def test_basic():
    p = normalize(base(), T)
    assert [d.weekday for d in p.days] == [0, 1, 2, 3, 4, 5, 6] and p.days[0].date == date(2026, 12, 14)
    assert p.use_hours and p.shifts[0].minutes == 480 and p.need[(5, "마감")] == 1


def test_year_is_nearest_to_today():
    assert normalize(base(period_start="12-14", period_end="12-20"), T).days[0].date == date(2026, 12, 14)
    assert normalize(base(period_start="01-04", period_end="01-10"), date(2026, 12, 28)).days[0].date == date(2027, 1, 4)


def test_period_over_new_year():
    p = normalize(base(period_start="12-28", period_end="01-03"), T)
    assert len(p.days) == 7 and p.days[-1].date == date(2027, 1, 3)


def test_no_period_gives_generic_week():
    p = normalize(base(period_start=None, period_end=None, rules=[rule("unavailable", who=["민수"], dates=["12-18"])]), T)
    assert len(p.days) == 7 and p.days[0].date is None and p.rules == ()
    assert p.dropped[0].reason == "기간을 날짜로 적어야 반영할 수 있습니다"


def test_who_resolution():
    a = base(staff=["민수", "김민수", "지영"], rules=[rule("unavailable", who=["민수가"], weekdays=["화"]),
                                                  rule("unavailable", who=["지영이"], weekdays=["수"]),
                                                  rule("unavailable", who=["철수"], weekdays=["목"])])
    p = normalize(a, T)
    assert [r.who for r in p.rules] == [("민수",), ("지영",)]
    assert p.dropped[0].reason == "직원 목록에 없는 이름입니다"


def test_everyone_and_weekday_time_forms():
    a = base(shifts=[shift("오픈", "7시", "15시 30분", 1), shift("마감", "15:30", "23:00", 1)],
             rules=[rule("max_days_week", who=["전원"], value=5), rule("unavailable", who=["민수"], weekdays=["월요일", "주말"])])
    p = normalize(a, T)
    assert p.shifts[0].start == 420 and p.shifts[0].end == 930
    assert p.rules[0].who == ("민수", "서준", "지영") and p.rules[0].text == "모두: 한 주(월-일) 5일까지"
    assert {w for r in p.rules if r.kind == "unavailable" for w in r.weekdays} == {0, 5, 6}


def test_unreadable_time_is_dropped():
    p = normalize(base(shifts=[shift("오픈", "아침", "점심", 1), shift("마감", "15:00", "23:00", 1)]), T)
    assert p.use_hours is False and "근무 시간을 읽지 못했습니다" in p.dropped[0].reason


def test_unsatisfiable_limit_is_dropped():
    p = normalize(base(rules=[rule("max_hours_week", who=["민수"], value=0, strict=True),
                              rule("max_hours_week", who=["지영"], value=0)]), T)
    assert [r.text for r in p.rules] == ["지영: 한 주(월-일) 0시간까지"]
    assert [d.reason for d in p.dropped] == ["지킬 수 없는 조건입니다"]


def test_max_hours_needs_times():
    p = normalize(base(shifts=[shift("오픈", None, None, 1)], rules=[rule("max_hours_week", who=["민수"], value=20)]), T)
    assert p.rules == () and p.dropped[0].reason == "근무 시간이 필요합니다"


def test_need_rule_changes_table():
    p = normalize(base(rules=[rule("need", shift=["마감"], weekdays=["토", "일"], value=2), rule("need", weekdays=["월"], value=0)]), T)
    assert p.need[(5, "마감")] == 2 and p.need[(0, "오픈")] == 0 and p.need[(0, "마감")] == 0


def test_rules_are_deduped_and_order_free():
    r1, r2 = rule("unavailable", who=["민수"], weekdays=["화"]), rule("apart", who=["지영", "서준"])
    assert normalize(base(rules=[r1, r2, r1]), T).rules == normalize(base(rules=[r2, r1]), T).rules
    assert normalize(base(rules=[rule("apart", who=["서준", "지영"])]), T).rules == normalize(base(rules=[r2]), T).rules


def test_other_requests_and_unknown_kind_are_kept_verbatim():
    p = normalize(base(other_requests=["공휴일은 주말처럼 해 줘."], rules=[{"kind": "min_days_week", "who": ["민수"], "value": 3}]), T)
    assert len(p.dropped) == 2 and {d.reason for d in p.dropped} == {"이 도구가 다루지 않는 조건입니다"}
    assert "공휴일은 주말처럼 해 줘" in [d.text for d in p.dropped]


def test_relative_period_gets_a_hint():
    p = normalize(base(period_start=None, period_end=None, other_requests=["다음 주"]), T)
    assert p.dropped[0].reason == "기간을 날짜로 적어 주십시오 (예: 2026-12-14부터 2026-12-20까지)"


def test_rule_texts():
    a = base(shifts=[shift("오픈", "07:00", "15:00", 1), shift("마감", "15:00", "23:00", 1)],
             rules=[rule("only_shift", who=["지영"], shift=["오픈"]),
                    rule("max_hours_week", who=["민수"], value=15, strict=True),
                    rule("no_sequence", shift=["마감", "오픈"]),
                    rule("needs_partner", who=["서준"], partners=["민수", "지영"]),
                    rule("fixed", who=["민수"], shift=["마감"], weekdays=["토"]),
                    rule("max_consecutive", value=5),
                    rule("need", shift=["마감"], weekdays=["토", "일"], value=2)])
    t = {r.kind: r.text for r in normalize(a, T).rules}
    assert t["only_shift"] == "지영: 오픈만 근무" and t["max_hours_week"] == "민수: 한 주(월-일) 15시간 미만"
    assert t["no_sequence"] == "마감 다음 날 오픈 없음" and t["needs_partner"] == "서준: 민수·지영 중 1명과 함께"
    assert t["fixed"] == "민수: 토 마감 고정" and t["max_consecutive"] == "연속 근무 5일까지" and t["need"] == "토·일 마감: 2명"


@pytest.mark.parametrize("kw", [dict(staff=["민수"]), dict(staff=[f"직원{i}" for i in range(13)]), dict(staff=["민수", "민수", "지영"]),
                                dict(period_start="2026-12-01", period_end="2027-01-01"), dict(period_start="2026-12-20", period_end="2026-12-14"),
                                dict(shifts=[shift("오픈", None, None, 4)]), dict(shifts=[shift(f"근무{i}", None, None, 1) for i in range(5)])])
def test_range_notice(kw):
    assert normalize(base(**kw), T).kind == "range"


def test_usage_notice_when_empty():
    assert normalize({"staff": [], "shifts": []}, T).kind == "usage"


def test_malformed_args_do_not_raise():
    assert normalize({}, T).kind == "usage"
    p = normalize({"staff": ["민수", "지영"], "shifts": [shift("오픈", None, None, 1)], "rules": None, "other_requests": None,
                   "period_start": None, "period_end": None}, T)
    assert len(p.days) == 7 and p.use_hours is False



# ---- Task 5b: 문장 손질 ----

ALL_KINDS_ARGS = dict(
    shifts=[shift("오픈", "07:00", "15:00", 1), shift("마감", "15:00", "23:00", 1)],
    rules=[rule("unavailable", who=["민수"], weekdays=["일"]),
           rule("only_shift", who=["지영"], shift=["오픈"]),
           rule("max_days_week", who=["전원"], value=5),
           rule("max_hours_week", who=["민수"], value=15, strict=True),
           rule("max_consecutive", value=5),
           rule("no_sequence", shift=["마감", "오픈"]),
           rule("apart", who=["지영", "서준"]),
           rule("needs_partner", who=["서준"], partners=["민수"]),
           rule("need", shift=["마감"], weekdays=["토"], value=2),
           rule("fixed", who=["민수"], shift=["마감"], weekdays=["토"])],
)


def test_no_tilde_in_rule_texts_or_dropped():
    p = normalize(base(**ALL_KINDS_ARGS, other_requests=["10시~12시에는 둘이 같이"]), T)
    assert {r.kind for r in p.rules} == {r.get("kind") for r in ALL_KINDS_ARGS["rules"]}
    assert not [r.text for r in p.rules if "~" in r.text]
    assert [d.text for d in p.dropped] == ["10시-12시에는 둘이 같이"]
    q = normalize(base(shifts=[shift("오픈", "아침", "점~심", 1), shift("마감", "15:00", "23:00", 1)]), T)
    assert all("~" not in d.text + d.reason for d in q.dropped)


def test_week_text_uses_hyphen():
    p = normalize(base(rules=[rule("max_days_week", who=["민수"], value=5), rule("max_hours_week", who=["지영"], value=20)]), T)
    assert {r.text for r in p.rules} == {"민수: 한 주(월-일) 5일까지", "지영: 한 주(월-일) 20시간까지"}


def test_everyone_prefix_for_all_who_kinds():
    names = ["민수", "지영", "서준"]
    for kind, kw, text in [
        ("unavailable", dict(weekdays=["일"]), "모두: 일 근무 불가"),
        ("only_shift", dict(shift=["오픈"]), "모두: 오픈만 근무"),
        ("max_days_week", dict(value=5), "모두: 한 주(월-일) 5일까지"),
        ("max_hours_week", dict(value=20), "모두: 한 주(월-일) 20시간까지"),
        ("fixed", dict(shift=["오픈"], weekdays=["토"]), "모두: 토 오픈 고정"),
        ("needs_partner", dict(partners=["민수"]), "모두: 민수 중 1명과 함께"),
    ]:
        for who in (["전원"], names, ["서준", "민수", "지영"]):
            (r,) = normalize(base(rules=[rule(kind, who=who, **kw)]), T).rules
            assert r.text == text, (kind, who, r.text)
    (r,) = normalize(base(rules=[rule("max_consecutive", who=names, value=5)]), T).rules
    assert r.text == "연속 근무 5일까지"


def test_everyone_two_ways_is_one_rule():
    a = rule("unavailable", who=["전원"], weekdays=["일"])
    b = rule("unavailable", who=["지영", "민수", "서준"], weekdays=["일"])
    assert len(normalize(base(rules=[a, b]), T).rules) == 1
    assert normalize(base(rules=[a, b]), T).rules == normalize(base(rules=[b, a]), T).rules


def test_dropped_rule_text_is_korean():
    rules = [rule("unavailable", who=["철수"], weekdays=["월"]),
             rule("max_consecutive", who=["철수"], value=3),
             rule("apart", shift=["오픈"]),
             rule("fixed"),
             {"kind": "min_days_week"}]
    texts = [d.text for d in normalize(base(rules=rules), T).dropped]
    assert sorted(texts) == sorted(["근무 불가: 철수", "연속 근무 상한: 철수", "같은 근무에 넣지 않음: 오픈", "고정 배치", "min_days_week"])


@pytest.mark.parametrize("bad", [float("inf"), float("-inf"), float("nan")])
def test_non_finite_numbers_do_not_raise(bad):
    p = normalize(base(rules=[rule("max_days_week", who=["민수"], value=bad)]), T)
    assert p.rules == () and p.dropped[0].reason == "0 이상의 정수가 필요합니다"
    n = normalize(base(shifts=[shift("오픈", "07:00", "15:00", bad)]), T)
    assert n.kind == "range"


@pytest.mark.parametrize("text,hint", [("다음 주", True), ("다음 주 근무표", True), ("다음 주 근무표.", True), ("내일부터", True),
    ("도윤가 주말에 근무한 주에는 그다음 주의 평일 근무를 다른 사람보다 한 번 적게 넣어 주세요", False),
    ("다음 주에 철수는 쉬게 해 줘", False)])
def test_relative_hint_only_for_period_phrases(text, hint):
    p = normalize(base(other_requests=[text]), T)
    assert (p.dropped[0].reason == "기간을 날짜로 적어 주십시오 (예: 2026-12-14부터 2026-12-20까지)") is hint
    if not hint:
        assert p.dropped[0].reason == "이 도구가 다루지 않는 조건입니다"


def test_apart_dropped_reason_unchanged_in_normalize():
    assert normalize(base(rules=[rule("apart", who=["지영"])]), T).dropped[0].reason == "두 사람의 이름이 필요합니다"
