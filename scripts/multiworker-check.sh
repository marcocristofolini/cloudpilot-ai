#!/usr/bin/env bash
# Local multi-worker check: 2 Uvicorn workers on a throwaway PostgreSQL, 12 concurrent approvals of ONE request.
# Expected: exactly one 200, the rest 409, exactly one Approved transition and one PR attempt, no tracebacks.
# Needs docker + `uv sync` in backend/. Uses only local containers; no credentials, no AWS, no GitHub.
set -euo pipefail
cd "$(dirname "$0")/../backend"
NAME=cp-pg-multiworker; PORT=8010; DB=postgresql+psycopg://postgres:test@127.0.0.1:55434/cp; LOG=$(mktemp)
cleanup() { [ -n "${PID:-}" ] && kill "$PID" 2>/dev/null || true; docker stop "$NAME" >/dev/null 2>&1 || true; }
trap cleanup EXIT
docker run -d --rm --name "$NAME" -e POSTGRES_PASSWORD=test -e POSTGRES_DB=cp -p 127.0.0.1:55434:5432 postgres:16-alpine >/dev/null
for _ in $(seq 1 30); do docker exec "$NAME" pg_isready -U postgres >/dev/null 2>&1 && break; sleep 1; done
DATABASE_URL=$DB uv run uvicorn app.main:app --port $PORT --workers 2 >"$LOG" 2>&1 & PID=$!
for _ in $(seq 1 30); do curl -sf localhost:$PORT/healthz >/dev/null && break; sleep 1; done
psql_() { docker exec "$NAME" psql -U postgres -d cp -tAc "$1"; }
psql_ "update teams set increase_approval_threshold_usd=0.1 where name='payments'" >/dev/null
U=localhost:$PORT/api; alice='Authorization: Bearer demo:alice'; bob='Authorization: Bearer demo:bob'
APP=$(curl -s -H "$alice" $U/applications | python3 -c "import sys,json;print(json.load(sys.stdin)[0]['id'])")
ID=$(curl -s -H "$alice" -H 'Content-Type: application/json' -d "{\"text\":\"I need an SQS queue for payment processing, with a DLQ, encryption, 14 days retention.\",\"application_id\":\"$APP\",\"environment\":\"dev\",\"region\":\"us-east-1\"}" $U/requests | python3 -c "import sys,json;print(json.load(sys.stdin)['id'])")
CODES=$(for _ in $(seq 1 12); do curl -s -o /dev/null -w "%{http_code}\n" -X POST -H "$bob" -H 'Content-Type: application/json' -d '{}' $U/requests/"$ID"/approve & done | sort | uniq -c | tr -s ' \n' ' '; wait)
APPROVED=$(psql_ "select count(*) from transitions where request_id='$ID' and to_state='Approved'")
PRS=$(psql_ "select count(*) from audit_log where resource='request/$ID' and action='pr.create'")
TB=$(grep -c Traceback "$LOG" || true)
echo "responses: $CODES| approved transitions: $APPROVED | PR attempts: $PRS | tracebacks: $TB"
[ "$APPROVED" = 1 ] && [ "$PRS" = 1 ] && [ "$TB" = 0 ] && echo "OK" || { echo "FAILED (log: $LOG)"; exit 1; }
