#!/usr/bin/env bash
# MCP Server 연결 확인. 사용: scripts/smoke.sh <서버 주소> [x-api-key]
set -euo pipefail
URL="${1:-http://localhost:8000/mcp}"
KEY="${2:-}"
call() {
  curl -s -X POST "$URL" -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream" \
    ${KEY:+-H "x-api-key: $KEY"} -d "$1"
}
call '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"smoke","version":"1"}}}' | cut -c1-200; echo
call '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' | cut -c1-200; echo
BODY='{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"make_roster","arguments":{"staff":["민수","지영","서준","하은","도윤"],"shifts":[{"name":"오픈","start":"07:00","end":"15:00","need":1},{"name":"마감","start":"15:00","end":"23:00","need":2}],"period_start":"2026-12-14","period_end":"2026-12-20","rules":[{"kind":"unavailable","who":["민수"],"weekdays":["화","목"]},{"kind":"max_hours_week","who":["지영"],"value":20},{"kind":"no_sequence","shift":["마감","오픈"]}],"other_requests":[]}}}'
A=$(call "$BODY"); B=$(call "$BODY")
[ "$A" = "$B" ] || { echo "DIFF"; exit 1; }
case "$A" in *"근무표: 2026-12-14"*) echo "SAME: 두 번 호출 결과가 같음" ;; *) echo "NO ROSTER"; echo "$A" | cut -c1-600; exit 1 ;; esac
echo "$A" | cut -c1-600
