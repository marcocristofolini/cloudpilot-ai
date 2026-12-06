#!/usr/bin/env bash
# End-to-end smoke test against a running stack (docker compose up). Exits non-zero on any failure.
set -euo pipefail
FRONT="${FRONT:-http://127.0.0.1:8080}"
API="${API:-http://127.0.0.1:8000}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
fail() { echo "SMOKE FAIL: $*" >&2; exit 1; }
req() { curl -fsS -H "Authorization: Bearer demo:$1" "${@:2}"; }

curl -fsS "$API/readyz" >/dev/null || fail "backend not ready"
curl -fsS "$FRONT/" >/dev/null || fail "frontend not serving"
app=$(req alice "$FRONT/api/applications" | python3 -c 'import sys,json;print(json.load(sys.stdin)[0]["id"])')

post() { # $1 user, $2 text -> prints "state|reason|request_id"
  python3 -c 'import json,sys;print(json.dumps({"text":sys.argv[1],"application_id":sys.argv[2]}))' "$2" "$app" |
    req "$1" -X POST "$FRONT/api/requests" -H 'Content-Type: application/json' -d @- |
    python3 -c 'import sys,json;d=json.load(sys.stdin);print(d["state"]+"|"+(d["reason"] or "")+"|"+d["id"])'
}

text=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["text"])' "$ROOT/examples/requests/sqs-payments.json")
IFS='|' read -r state _ rid <<<"$(post alice "$text")"
[ "$state" = "Completed" ] || fail "flagship request ended in $state"

inj=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["text"])' "$ROOT/examples/requests/prompt-injection.json")
IFS='|' read -r state reason _ <<<"$(post alice "$inj")"
[ "$state" = "Rejected" ] && [[ "$reason" == *prompt_injection_suspected* ]] || fail "injection not rejected ($state)"

code=$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer demo:carol" "$FRONT/api/requests/$rid")
[ "$code" = "404" ] || fail "cross-team read returned $code, expected 404"

blocked=$(req alice -X POST "$FRONT/api/review" -H 'Content-Type: application/json' -d '{"fixture":"s3-public-bad"}' |
  python3 -c 'import sys,json;print(json.load(sys.stdin)["status"])')
[ "$blocked" = "blocked" ] || fail "public bucket fixture was $blocked"
echo "SMOKE OK: flagship request Completed, injection Rejected, team isolation 404, public bucket blocked"
