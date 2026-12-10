"""시나리오 6개의 입력 문장으로 엔드포인트 요청 본문(scenarios/body/NN.json)을 쓴다. 사용: python scripts/make_bodies.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scenarios.scenarios import SCENARIOS


def body(text: str) -> str:
    return json.dumps({"input_value": text, "input_type": "chat", "output_type": "chat"}, ensure_ascii=False) + "\n"


def main() -> None:
    out = ROOT / "scenarios" / "body"
    out.mkdir(exist_ok=True)
    for i, s in enumerate(SCENARIOS, 1):
        (out / f"{i:02d}.json").write_text(body(s["input"]), encoding="utf-8")


if __name__ == "__main__":
    main()
