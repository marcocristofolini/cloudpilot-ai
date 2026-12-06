# Architecture

Legend: **[built]** implemented and tested · **[stub]** implemented but never run against the real service · **[planned]** not built.

## Built (MVP)
- **Platform API [built]** — FastAPI, SQLAlchemy 2, PostgreSQL. Demo identity dependency (`app/auth.py`) is the single seam for OIDC.
- **Persistence [built]** — teams, users, applications, requests, state transitions, audit log, AI usage. Plans, module versions,
  validation, review (policy + risk), cost estimate and PR result are stored as JSON on the request row (a deliberate simplification; split when querying them matters).
  Tables come from `create_all`; **no migrations yet**.
- **Catalog + renderer [built]** — `app/catalog.py` is the contract; `app/terraform.py` renders `module` blocks that are `terraform fmt` clean.
  A drift test asserts rendered arguments match each module's `variables.tf`.
- **Policy engine [built]** — `policies/rego/main.rego` evaluated by `opa eval` (backend) and Conftest (CI). Fails closed if OPA is unavailable.
- **Preview plan** — real plans need AWS credentials and a provider run; the MVP instead builds a *plan-shaped* JSON mirroring what the approved module creates
  (`cloudpilot_source: synthetic-from-catalog`) so the same policies and FinOps run on it. It is always labelled as synthetic.
- **Workflow [built]** — explicit state machine (`Draft → Validating → Awaiting Approval/Approved/Rejected → Completed`). Only humans, or the policy engine on a clean review, can reach `Approved`.
- **AI Gateway [built]** — see [ai-governance.md](ai-governance.md).
- **MCP server [built]** — see [mcp.md](mcp.md).
- **Observability [built]** — JSON logs with correlation ID, Prometheus metrics at `/metrics`, OpenTelemetry spans exported only when `OTEL_EXPORTER_OTLP_ENDPOINT` is set.
- **Portal [built]** — React/TypeScript SPA behind nginx (proxies `/api`). This is **not Backstage**.

## Planned (not built)
- **Backstage [planned]** — a Backstage frontend plugin + scaffolder action calling the same `/api` (catalog, request form, request/plan views). The React portal is the functional reference UI until then.
- **OIDC [planned]** — replace `current_user` with token validation; map claims to team/role.
- **Real plans [planned]** — a sandboxed pipeline runs `terraform plan` using GitHub OIDC → least-privilege, read-only AWS role (trust policy restricted by repo, branch/environment); the plan JSON feeds the existing reviewer. `terraform apply` stays out of scope for CloudPilot.
- **Step Functions [planned]** — durable approvals, retries, distributed execution. The in-process state machine is intentionally small; the transition table maps directly onto a state-machine definition.
- **AWS runtime [planned]** — ECS Fargate (backend), managed PostgreSQL, S3 for artifacts/state (encrypted, versioned), Bedrock for inference, OpenTelemetry Collector + managed or self-hosted Prometheus/Grafana.
- **Infracost, AWS inventory/compliance, idle-resource detection [planned]** — need real accounts and data; no access is simulated.
