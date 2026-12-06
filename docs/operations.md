# Operations

## Run
`docker compose up --build` (see README). Health: `GET /healthz` (liveness), `GET /readyz` (database + `opa` binary). Metrics: `GET /metrics`.
Logs are JSON with a `correlation_id` (accepts/returns `X-Correlation-ID`). Data lives in the `pgdata` volume; `docker compose down -v` deletes it.

## Metrics emitted (observed)
`cp_http_requests_total`, `cp_http_request_seconds`, `cp_terraform_ops_total`, `cp_policy_evaluations_total`, `cp_ai_calls_total`, `cp_ai_tokens_total`,
`cp_ai_call_seconds`, `cp_mcp_calls_total`, `cp_approvals_total`, `cp_pull_requests_total`, `cp_cost_estimate_usd`. Traces: OpenTelemetry, exported when `OTEL_EXPORTER_OTLP_ENDPOINT` is set.
A small Grafana dashboard ships in `ops/grafana/dashboards` (profile `observability`).

## Proposed SLIs / SLOs (targets are proposals — nothing here has been measured)
| SLI | Definition | Proposed SLO |
|---|---|---|
| API availability | non-5xx / all requests (`cp_http_requests_total`) | 99.5 % / 30 d |
| API latency | p95 of `cp_http_request_seconds` for `/api/*` excluding request creation | < 500 ms |
| Error rate | 5xx share | < 1 % |
| Validation time | request creation (interpret → policies → estimate) p95 | < 5 s (local provider) |
| Request processing | time from submit to `Awaiting Approval`/`Completed` | < 10 s p95 |
| Approval time | `Awaiting Approval` → decision | tracked, no target (human) |
| AI Gateway availability | `ok` / (`ok` + `failed:*`) in `cp_ai_calls_total` (blocks excluded) | 99 % |
| MCP errors | non-`ok` share of `cp_mcp_calls_total` excluding `denied` | < 2 % |

## Hardware
Docker 24+ with Compose v2; ~4 GB RAM and 2 CPUs free; ~3 GB disk for images (more with the observability profile). Running backend tests locally additionally needs `uv`; Terraform tests need `terraform` and network access to download the AWS provider.
