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


## `TERRAFORM_VALIDATE=true`

Off by default. When enabled, every request runs `terraform fmt/init/validate` in a fresh temporary directory.
`terraform init` re-downloads the AWS provider on each call (slow, needs network). Set a shared
`TF_PLUGIN_CACHE_DIR` if you turn this on routinely; the app does not manage a cache.

## AI Gateway timeouts

The gateway's timeout (`DEFAULT_TIMEOUT_S`, 30 s) is deliberately larger than the Bedrock client's connect + read
timeouts (5 s + 20 s). Python cannot cancel a running thread, so the provider's own network timeout is what ends a hung
call; the gateway timeout only stops waiting. A test keeps the relationship intact.

## Not verified against real services

These paths are covered only by mocked or stubbed tests. They have **never been run** against the real service. Nothing below was executed with credentials, and no AWS cost was incurred.

| Scenario | What the tests do instead | Needed to verify |
|---|---|---|
| **Amazon Bedrock** (`BEDROCK_ENABLED=true`): request/response shape, error mapping, the 5 s + 20 s client timeouts, token accounting from real `usage` | A stub provider returns canned responses and failures | `BEDROCK_ENABLED=true`, `BEDROCK_REGION`, AWS credentials from the default chain (`AWS_PROFILE` or role), model access granted in the account |
| **GitHub App** PR creation: installation token, branch + file push, PR open, repo allowlist, `cloudpilot/*` branch guard | A fake client records calls | `GITHUB_APP_ID`, `GITHUB_INSTALLATION_ID`, `GITHUB_APP_PRIVATE_KEY`, `GITHUB_ALLOWED_REPOS` (a **scratch** repo), `GITHUB_BASE_BRANCH` |
| **Multi-worker Uvicorn under sustained load** | Only the short check below. No soak, no p95/p99, no failover | A load tool and a staging-sized PostgreSQL |

### Safe way to run each

- **Bedrock:** use a sandbox AWS account and a least-privilege role allowing only `bedrock:InvokeModel` on the one model. Set a budget alert first. Send a handful of short prompts, then read `/api/ai/usage` to confirm tokens and errors were recorded. Never point this at a production account.
- **GitHub App:** create the App on a throwaway repo with `contents: write` and `pull_requests: write` only, and put just that repo in `GITHUB_ALLOWED_REPOS`. Check that the PR opens, is never merged, and that a branch outside `cloudpilot/*` is refused. Delete the repo afterwards. Keep the private key out of the repo and shell history.
- **Multi-worker:** `scripts/multiworker-check.sh` starts a throwaway PostgreSQL container and 2 Uvicorn workers, then fires 12 concurrent approvals of one request. Expected: one `200`, eleven `409`, one `Approved` transition, one PR attempt, no tracebacks. It uses local containers only. It caught two real defects (concurrent schema creation crashed on PostgreSQL, and the losing request's audit row overflowed a `varchar(64)`); both are fixed and covered by tests.
