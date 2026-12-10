import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scenarios.scenarios import SCENARIOS
from shift_roster.core import make_roster_text

TODAY = __import__("datetime").date(2026, 12, 10)


def test_dump_is_stable():
    args = SCENARIOS[0]["args"]
    a = make_roster_text(copy.deepcopy(args), TODAY)
    assert a == make_roster_text(copy.deepcopy(args), TODAY)
    flipped = copy.deepcopy(args)
    flipped["rules"].reverse()
    flipped["staff"].reverse()
    b = make_roster_text(flipped, TODAY)
    rules = lambda t: [l for l in t.splitlines() if l.startswith("RULE=")]
    assert rules(a) == rules(b) and len(rules(a)) == 3


def test_dump_lines():
    text = make_roster_text(copy.deepcopy(SCENARIOS[0]["args"]), TODAY)
    lines = text.splitlines()
    assert lines[0] == "STAFF=민수, 지영, 서준, 하은, 도윤"
    assert "SHIFT=오픈|07:00|15:00|1" in lines
    assert "DAYS=2026-12-14~2026-12-20 7" in lines


def test_usage_notice():
    text = make_roster_text(copy.deepcopy(SCENARIOS[5]["args"]), TODAY)
    assert text.startswith("NOTICE=usage")


def test_debug_pad():
    args = copy.deepcopy(SCENARIOS[0]["args"])
    args["staff"].append("__pad:5000")
    text = make_roster_text(args, TODAY)
    assert len(text) == 5000
    assert text.splitlines()[-1] == "END-OF-PAD"
    assert "__pad" not in text
