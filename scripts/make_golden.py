"""시나리오 6개의 기준 결과를 쓴다. 사용: PYTHONPATH=src python scripts/make_golden.py --out DIR"""
import argparse
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scenarios.scenarios import SCENARIOS
from shift_roster.core import make_roster_text

TODAY = datetime.date(2026, 12, 10)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    out = Path(parser.parse_args().out)
    out.mkdir(parents=True, exist_ok=True)
    for i, s in enumerate(SCENARIOS, 1):
        (out / f"{i:02d}.md").write_text(make_roster_text(s["args"], TODAY), encoding="utf-8")


if __name__ == "__main__":
    main()
