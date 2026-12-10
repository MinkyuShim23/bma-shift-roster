#!/usr/bin/env bash
# 운영 엔드포인트에 시나리오 1개를 보내고, 결과를 기준 결과와 글자 단위로 비교한다.
# 사용: KEY="<API 키>" ./scripts/try.sh <시나리오 번호 1-6>
set -euo pipefail
# 운영 엔드포인트 기본 주소. 새 릴리즈를 배포하면 주소가 바뀌므로 이 줄을 고친다. 환경 변수 URL 이 있으면 그 값을 쓴다.
DEFAULT_URL="https://shift-roster-b42dba.agent.be-myagent.ai/agent/v1/run"
URL="${URL:-$DEFAULT_URL}"

N="${1:-}"
if [ -z "${KEY:-}" ] || ! [[ "$N" =~ ^[1-6]$ ]]; then
  echo '사용: KEY="<API 키>" ./scripts/try.sh <시나리오 번호 1-6>'
  exit 2
fi
case "${BASH_SOURCE[0]}" in */*) HERE="${BASH_SOURCE[0]%/*}" ;; *) HERE=. ;; esac
ROOT="$(cd "$HERE/.." && pwd)"
NN="0$N"

RESP="$(curl -sS --max-time 180 -w $'\n%{http_code}' -X POST "$URL" \
  -H "Content-Type: application/json" -H "x-api-key: $KEY" \
  --data @"$ROOT/scenarios/body/$NN.json")" || { echo "요청을 보내지 못했습니다 (curl 종료 코드 $?)"; exit 1; }
STATUS="${RESP##*$'\n'}"
BODY="${RESP%$'\n'*}"

python3 -c '
import json, sys
status, golden, nn = sys.argv[1:4]
sys.stdout.reconfigure(encoding="utf-8")
raw = sys.stdin.buffer.read().decode("utf-8")[:-1]  # <<< 가 붙인 줄바꿈 1개를 뗀다
if not status.startswith("2"):
    print(f"HTTP 오류 {status}: {raw[:300]}")
    sys.exit(1)
try:
    text = json.loads(raw)["outputs"][0]["outputs"][0]["results"]["message"]["text"]
except (ValueError, KeyError, IndexError, TypeError):
    print(f"응답에서 결과 글을 찾지 못했습니다: {raw[:300]}")
    sys.exit(1)
print(text)
print()
want = open(golden, encoding="utf-8").read()
if text == want:
    print(f"같음: 기대 결과(scenarios/golden/{nn}.md)와 글자 단위로 같습니다")
else:
    i = next((k for k, (a, b) in enumerate(zip(text, want)) if a != b), min(len(text), len(want)))
    print(f"다름: 기대 결과(scenarios/golden/{nn}.md)와 {i + 1}번째 글자부터 다릅니다")
    sys.exit(1)
' "$STATUS" "$ROOT/scenarios/golden/$NN.md" "$NN" <<< "$BODY"
