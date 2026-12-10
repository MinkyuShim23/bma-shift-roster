"""시나리오 6개: 제목, 입력 문장, 모델이 뽑아야 할 도구 인자."""


def _shift(name, start, end, need):
    return {"name": name, "start": start, "end": end, "need": need}


def _rule(kind, who=(), shift=(), weekdays=(), dates=(), value=None, strict=False, partners=()):
    return {
        "kind": kind, "who": list(who), "shift": list(shift), "weekdays": list(weekdays),
        "dates": list(dates), "value": value, "strict": strict, "partners": list(partners),
    }


SCENARIOS = [
    {
        "title": "카페 한 주",
        "input": "2026년 12월 14일부터 12월 20일까지 카페 근무표 짜 줘. 직원은 민수, 지영, 서준, 하은, 도윤. 오픈 07시~15시 1명, 마감 15시~23시 2명. 민수는 화요일 목요일 불가. 지영이는 주 20시간까지. 마감한 다음 날 오픈은 넣지 말아 줘.",
        "args": {
            "staff": ["민수", "지영", "서준", "하은", "도윤"],
            "shifts": [_shift("오픈", "07:00", "15:00", 1), _shift("마감", "15:00", "23:00", 2)],
            "period_start": "2026-12-14", "period_end": "2026-12-20",
            "rules": [
                _rule("unavailable", who=["민수"], weekdays=["화", "목"]),
                _rule("max_hours_week", who=["지영"], value=20),
                _rule("no_sequence", shift=["마감", "오픈"]),
            ],
            "other_requests": [],
        },
    },
    {
        "title": "사람이 모자란 빵집",
        "input": "2026년 12월 14일부터 12월 20일까지 빵집 근무표. 직원은 정우, 수아, 태민 3명. 오전 06시~14시 1명, 오후 14시~22시 2명. 정우는 수요일에 못 나와요. 한 사람이 주 5일까지만 일해요.",
        "args": {
            "staff": ["정우", "수아", "태민"],
            "shifts": [_shift("오전", "06:00", "14:00", 1), _shift("오후", "14:00", "22:00", 2)],
            "period_start": "2026-12-14", "period_end": "2026-12-20",
            "rules": [
                _rule("unavailable", who=["정우"], weekdays=["수"]),
                _rule("max_days_week", who=["전원"], value=5),
            ],
            "other_requests": [],
        },
    },
    {
        "title": "반영하지 못하는 조건",
        "input": "2026-12-14부터 2026-12-20까지 카페 근무표 짜 줘. 직원은 민수, 지영, 서준, 하은, 도윤, 유나. 오전 10:00-13:00 2명, 오후 13:00-16:00 1명. 하은이랑 서준이는 같은 시간에 넣지 말아 줘. 다들 학기 중이라 모두 주 15시간 미만으로 해 줘. 지난주 주말에 일한 사람은 이번 주말에 빼 줘. 공휴일은 주말처럼 해 줘.",
        "args": {
            "staff": ["민수", "지영", "서준", "하은", "도윤", "유나"],
            "shifts": [_shift("오전", "10:00", "13:00", 2), _shift("오후", "13:00", "16:00", 1)],
            "period_start": "2026-12-14", "period_end": "2026-12-20",
            "rules": [
                _rule("apart", who=["하은", "서준"]),
                _rule("max_hours_week", who=["전원"], value=15, strict=True),
            ],
            "other_requests": ["지난주 주말에 일한 사람은 이번 주말에 빼 줘", "공휴일은 주말처럼 해 줘"],
        },
    },
    {
        "title": "편의점 한 주",
        "input": "편의점 근무표입니다. 기간은 2026-12-21부터 2026-12-27까지. 직원: 가은, 나래, 다솜, 라희, 마루, 바다. 오전 07:00-15:00 1명, 오후 15:00-23:00 2명. 토요일과 일요일 오후는 3명. 가은이는 12월 25일 쉬어요. 나래는 오전만 가능합니다. 다솜이는 토요일 오후 고정이에요. 마루는 신입이라 가은이나 라희와 같이 넣어 줘. 모두 주 5일까지만.",
        "args": {
            "staff": ["가은", "나래", "다솜", "라희", "마루", "바다"],
            "shifts": [_shift("오전", "07:00", "15:00", 1), _shift("오후", "15:00", "23:00", 2)],
            "period_start": "2026-12-21", "period_end": "2026-12-27",
            "rules": [
                _rule("need", shift=["오후"], weekdays=["토", "일"], value=3),
                _rule("unavailable", who=["가은"], dates=["12-25"]),
                _rule("only_shift", who=["나래"], shift=["오전"]),
                _rule("fixed", who=["다솜"], shift=["오후"], weekdays=["토"]),
                _rule("needs_partner", who=["마루"], partners=["가은", "라희"]),
                _rule("max_days_week", who=["전원"], value=5),
            ],
            "other_requests": [],
        },
    },
    {
        "title": "병동 3교대 한 달",
        "input": "2027년 1월 병동 근무표 짜 줘. 기간은 2027-01-01부터 2027-01-31까지. 간호사는 김하나, 이두리, 박세나, 최네모, 정다온, 강여름, 조일곱, 윤여덟 8명. 데이 07:00-15:00 2명, 이브닝 15:00-23:00 2명, 나이트 23:00-07:00 1명. 나이트는 연속 3일까지. 나이트 다음 날 데이와 이브닝은 넣지 않습니다. 이브닝 다음 날 데이도 넣지 않습니다. 연속 근무는 5일까지. 김하나는 1월 12일 휴무, 박세나는 1월 24일과 25일 휴무.",
        "args": {
            "staff": ["김하나", "이두리", "박세나", "최네모", "정다온", "강여름", "조일곱", "윤여덟"],
            "shifts": [
                _shift("데이", "07:00", "15:00", 2),
                _shift("이브닝", "15:00", "23:00", 2),
                _shift("나이트", "23:00", "07:00", 1),
            ],
            "period_start": "2027-01-01", "period_end": "2027-01-31",
            "rules": [
                _rule("max_consecutive", shift=["나이트"], value=3),
                _rule("no_sequence", shift=["나이트", "데이"]),
                _rule("no_sequence", shift=["나이트", "이브닝"]),
                _rule("no_sequence", shift=["이브닝", "데이"]),
                _rule("max_consecutive", value=5),
                _rule("unavailable", who=["김하나"], dates=["01-12"]),
                _rule("unavailable", who=["박세나"], dates=["01-24", "01-25"]),
            ],
            "other_requests": [],
        },
    },
    {
        "title": "사용법 안내",
        "input": "안녕하세요. 무엇을 할 수 있나요?",
        "args": {
            "staff": [], "shifts": [], "period_start": None, "period_end": None,
            "rules": [], "other_requests": [],
        },
    },
]
