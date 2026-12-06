# CloudPilot AI

AI-powered Internal Developer Platform with secure infrastructure provisioning, policy validation and FinOps guardrails.

A developer describes infrastructure in natural language ("an SQS queue for payments with a DLQ, encryption, 14-day
retention and backlog alarms"). CloudPilot maps it to an **approved catalog module**, renders Terraform deterministically,
validates it, runs **OPA/Rego policies**, estimates cost, asks a human to approve when required, and prepares a pull request.

> **Principle:** the AI interprets and recommends. The catalog defines what may be used. Deterministic code validates.
> Policies authorize or block. Humans approve sensitive changes. The model is never the authority on security.

This is an MVP / portfolio project, **not a production service**. Read [Status](#status-what-is-real) before relying on anything.

## Status: what is real

| Area | State |
|---|---|
| FastAPI backend, PostgreSQL persistence, team isolation, audit trail | **Implemented and tested** |
| Approved catalog (S3, SQS+DLQ), deterministic Terraform rendering, real `terraform fmt/init/validate` in tests/CI | **Implemented and tested** |
| Rego policies (32 unit tests), run through `opa eval` and Conftest | **Implemented and tested** |
| Terraform PR Reviewer on plan JSON (fixtures + user-supplied plans) | **Implemented and tested** |
| AI Gateway (allowlist, limits, rate limit, redaction, injection screen, fallback, audit) with local deterministic provider | **Implemented and tested** |
| Workflow state machine + human approval | **Implemented and tested** |
| MCP server (10 tools, stdio, per-tool authorization, audit) | **Implemented and tested** |
| React developer portal | **Implemented and tested** (standalone React app, **not** Backstage) |
| Docker Compose stack, Prometheus/Grafana profile | **Implemented and verified** locally (Postgres, API, UI, scrape, dashboard) |
| FinOps | **Implemented with demonstration prices only** (see [docs/finops.md](docs/finops.md)) — not AWS pricing |
| Amazon Bedrock provider | **Implemented, unit-tested with a stub client; never called against real AWS** |
| GitHub App pull requests | **Implemented, unit-tested with a mock transport; never called against real GitHub.** Without credentials the API reports PR creation as *unavailable* |
| Authentication | **Demo identities only** (`Bearer demo:<user>`). OIDC is planned |
| Backstage plugin, AWS Step Functions, ECS Fargate, Infracost ingestion, AWS inventory/compliance, real deployments | **Planned, not built** |

`Completed` means *preparation and validation finished*. **Nothing is ever provisioned**: no `terraform apply`, no AWS resources.

## Architecture

```mermaid
flowchart LR
  UI[React portal] -->|HTTP| API[FastAPI platform API]
  MCP[MCP server stdio] --> API
  API --> GW[AI Gateway]
  GW --> LP[Local provider]
  GW -.optional.-> BR[Amazon Bedrock]
  API --> CAT[Approved catalog] --> TF[Terraform renderer]
  API --> OPA[OPA / Rego policies]
  API --> FIN[FinOps demo estimates]
  API --> WF[State machine + approvals]
  API --> DB[(PostgreSQL)]
  API -.optional.-> GH[GitHub App PR]
  API --> OBS[Prometheus / OpenTelemetry]
```

One backend process holds all modules (no microservices): `catalog`, `terraform`, `policy`, `finops`, `reviewer`,
`ai_gateway`, `workflow`, `pipeline`, `github`, `mcp_server`. Details: [docs/architecture.md](docs/architecture.md).

## Request flow

1. Validate input (size, secrets redacted, injection screened) → 2. AI Gateway interprets into a typed `Intent`
→ 3. catalog accepts only approved modules and parameters → 4. render Terraform → 5. validate →
6. build a plan-shaped preview and run Rego policies → 7. FinOps estimate → 8. risk + explanation →
9. `Rejected` (policy block) / `Awaiting Approval` (human needed) / `Approved` (clean, low criticality) →
10. `Completed` (PR attempted if configured). Every transition and AI call is audited.

## Quick start

Requirements: Docker 24+ with Compose v2, ~4 GB free RAM, 2 CPUs, ~3 GB disk for images. No AWS, Bedrock or API keys.

```bash
docker compose up --build            # postgres + backend + frontend
./scripts/smoke.sh                   # optional end-to-end check
```

| What | URL |
|---|---|
| Portal | http://localhost:8080 |
| API | http://localhost:8000 |
| OpenAPI docs | http://localhost:8000/docs |
| Metrics | http://localhost:8000/metrics |

Optional observability: `docker compose --profile observability up` → Prometheus http://localhost:9090, Grafana http://localhost:3000 (admin / `GRAFANA_ADMIN_PASSWORD`).
Copy `.env.example` to `.env` for overrides (never commit `.env`).

Demo users (switch in the UI): `alice` (developer, payments), `bob` (approver, payments), `carol` (developer, data), `dave` (approver, data).
Try the example in `examples/requests/`, or the plan reviewer with fixtures from `examples/terraform-plans/`.

## Development and tests

```bash
cd backend  && uv sync && uv run ruff check . && uv run mypy app && uv run pytest -q   # SQLite by default
cd frontend && npm ci && npm run lint && npm run typecheck && npm test && npm run build
opa test policies/rego policies/tests && conftest test --policy policies/rego examples/terraform-plans/sqs-secure-create.json
```
Set `TEST_DATABASE_URL=postgresql+psycopg://...` to run the backend suite on PostgreSQL (CI does). Terraform-dependent tests
skip when `terraform` is not installed.

## Components

- **Catalog** — versioned modules (`aws-s3-bucket`, `aws-sqs-queue`) with typed, bounded parameters (`extra="forbid"`), secure defaults, approved regions, mandatory tags (`team`, `application`, `environment`, `cost_center`). The model can pick a module and fill allowed parameters; nothing else.
- **AI Gateway** — [docs/ai-governance.md](docs/ai-governance.md).
- **Terraform PR Reviewer** — parses `terraform show -json`, reports created/updated/deleted/replaced resources, critical and IAM changes, runs the same Rego rules, labels the source (*fixture*, *user-supplied plan*, *synthetic preview*) and lists what is unavailable.
- **Policies** — `policies/rego/main.rego`: encryption, public exposure, IAM wildcards, open security groups, tags, regions, destructive/critical/production changes, cost guardrails. Results carry code, resource, severity, evidence, message and recommended action.
- **FinOps** — [docs/finops.md](docs/finops.md).
- **MCP** — [docs/mcp.md](docs/mcp.md). **Security** — [docs/security.md](docs/security.md). **Operations/SLOs** — [docs/operations.md](docs/operations.md).

## Optional integrations

- **Bedrock:** `uv sync --extra bedrock`, set `BEDROCK_ENABLED=true`, `AI_MODEL_CHAIN`, `AI_ALLOWED_MODELS` (see `.env.example`). Credentials come from the AWS default chain (IAM role); never put keys in files. Untested against real AWS.
- **GitHub App PRs:** set `GITHUB_APP_ID`, `GITHUB_INSTALLATION_ID`, `GITHUB_APP_PRIVATE_KEY`, `GITHUB_ALLOWED_REPOS`. PRs are never merged and only target `cloudpilot/*` branches under `infra/terraform/stacks/`.

## CI/CD

GitHub Actions (`.github/workflows`): **CI** (backend on PostgreSQL, frontend, policies + Terraform, Docker build + smoke test) and **Security**
(Gitleaks, Trivy fs + images, Checkov, pip-audit, npm audit; also weekly). Actions are pinned to full commit SHAs, permissions are
`contents: read`, runs are concurrency-controlled, nothing is deployed or pushed to a registry. Dependabot updates weekly.

## Limitations

Demo identity; demonstration prices; synthetic preview plans (no AWS access to produce real plans); in-memory rate limiting
(single process); tables created with `create_all` (no migrations yet); local-provider interpretation is rule-based (pt-BR/English patterns).

## Next phases

OIDC; Backstage plugin; real `terraform plan` in a sandboxed pipeline with GitHub OIDC → AWS role; Infracost ingestion; Step Functions for
durable approvals; ECS Fargate deployment; remote authenticated MCP transport; Alembic migrations; more modules (SNS, DynamoDB, RDS, Lambda, IAM, SG).
