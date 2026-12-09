**English** | [Português](README.pt-BR.md)

# CloudPilot AI

AI-powered Internal Developer Platform with secure infrastructure provisioning, policy validation and FinOps guardrails.

## What it is and the problem it solves

Provisioning cloud infrastructure through tickets is slow, and letting developers (or an AI) write arbitrary Terraform is unsafe. A developer describes what they need in natural language ("an SQS queue for payments with a DLQ, encryption, 14-day retention and backlog alarms"). CloudPilot maps it to an **approved catalog module**, renders Terraform deterministically, validates it, runs **OPA/Rego policies**, estimates cost, asks a human to approve when required, and prepares a pull request.

> **Principle:** the AI interprets and recommends. The catalog defines what may be used. Deterministic code validates. Policies authorize or block. Humans approve sensitive changes. The model is never the authority on security.

This is an MVP / portfolio project, **not a production service**. Read [Status](#status-what-is-real) before relying on anything.

## Status: what is real

| Area | State |
|---|---|
| FastAPI backend, PostgreSQL persistence, team isolation, audit trail | **Implemented and tested** |
| Approved catalog (S3, SQS+DLQ), deterministic Terraform rendering, real `terraform fmt/init/validate` in tests/CI | **Implemented and tested** |
| Rego policies (unit-tested), run through `opa eval` and Conftest | **Implemented and tested** |
| Terraform PR Reviewer on plan JSON (fixtures + user-supplied plans) | **Implemented and tested** |
| AI Gateway (allowlist, limits, rate limit, redaction, injection screen, fallback, audit) with local deterministic provider | **Implemented and tested** |
| Workflow state machine + human approval (atomic compare-and-set transitions) | **Implemented and tested** |
| MCP server (10 tools, stdio, per-tool authorization, audit) | **Implemented and tested** |
| React developer portal, bilingual (pt-BR / en) | **Implemented and tested** (standalone React app, **not** Backstage) |
| Docker Compose stack, Prometheus/Grafana profile | **Implemented and verified** locally |
| FinOps | **Implemented with demonstration prices only** ([docs/finops.md](docs/finops.md)), not AWS pricing |
| Amazon Bedrock provider | **Unit-tested with a stub client only; never called against real AWS** |
| GitHub App pull requests | **Unit-tested with a mock transport only; never called against real GitHub.** Without credentials the API reports PR creation as *unavailable* |
| Authentication | **Demo identities only** (`Bearer demo:<user>`). OIDC is planned |
| Backstage plugin, Step Functions, ECS Fargate, Infracost, AWS inventory/compliance, real deployments | **Planned, not built** |

`Completed` means *preparation and validation finished*. **Nothing is ever provisioned**: no `terraform apply`, no AWS resources.

## Main features

- Natural-language requests (pt-BR and English) mapped to an allowlisted module with typed parameters (`extra="forbid"`); secure settings are never model-controlled.
- Deterministic Terraform, validated; Rego policies as the only authority; fail-closed policy engine.
- Terraform PR Reviewer: created/updated/deleted/replaced resources, critical and IAM changes, risk level, explanation, provenance label.
- FinOps estimates (demo prices; missing price = `unpriced`, never 0) and budget guardrails.
- Explicit workflow with human approval (same team, not the requester); full audit trail.
- AI Gateway with agent authorization, limits, redaction, injection screen, fallback, accounting and audit.
- MCP server exposing 10 tools; optional GitHub PR automation (never merges, never applies).
- Observability: JSON logs with correlation id, Prometheus metrics, optional OpenTelemetry, Grafana dashboard.

## Dashboard

Screenshots of the running portal in demo mode (demo identities, demo prices, local AI provider). The approval screens use the demo user *Bob*, an approver of the payments team, and the payments team's approval threshold was lowered to US$ 0.10 so that a small request waits for approval. Messages produced by the API (plan summary, findings) are in English even when the portal is in Portuguese.

| Overview (approver) | Approvals |
|---|---|
| <img src="docs/media/screenshots/en-overview.png" alt="Overview with request counts and recent requests" width="100%"> | <img src="docs/media/screenshots/en-approvals.png" alt="Approvals queue" width="100%"> |
| **Request: policies, risk and cost** | **Catalog** |
| <img src="docs/media/screenshots/en-request-policies.png" alt="Request detail, policies and risk tab" width="100%"> | <img src="docs/media/screenshots/en-catalog.png" alt="Service catalog" width="100%"> |
| **AI Gateway** | **Portuguese (pt-BR) and mobile** |
| <img src="docs/media/screenshots/en-ai-gateway.png" alt="AI Gateway usage and limits" width="100%"> | <img src="docs/media/screenshots/pt-BR-overview.png" alt="Overview in Portuguese" width="49%"> <img src="docs/media/screenshots/en-mobile-overview.png" alt="Overview on a phone" width="24%"> |

## Architecture and diagrams

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/architecture/system-architecture.dark.svg">
    <img src="docs/architecture/system-architecture.light.svg" alt="CloudPilot AI system architecture: portal, FastAPI, workflow, AI Gateway, policy engine, FinOps, MCP, GitHub and observability" width="100%">
  </picture>
</p>

*System architecture, generated with [Archify](https://github.com/tt-a1i/archify) from the code. Amazon Bedrock and GitHub are optional and have never been run against the real services; Conftest is CI-only tooling. Interactive version: [system-architecture.html](docs/architecture/system-architecture.html) (open it locally).*

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/architecture/infrastructure-request-flow.dark.svg">
    <img src="docs/architecture/infrastructure-request-flow.light.svg" alt="Infrastructure request flow: developer, portal and API, AI Gateway, catalog allowlist, Terraform, policy engine, FinOps, human approval, then Completed with a pull request or Rejected" width="100%">
  </picture>
</p>

*Request flow. The catalog allowlist and the policy engine decide; the AI Gateway only interprets the text. A clean review is auto-approved, otherwise a human approver (same team, not the requester) decides. `Completed` means a pull request was opened, never that anything was deployed. Interactive version: [infrastructure-request-flow.html](docs/architecture/infrastructure-request-flow.html).*

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/media/request-flow-story.en.dark.svg">
    <img src="docs/media/request-flow-story.en.light.svg" alt="Animated walkthrough of a request: understand the text, catalog allowlist, Terraform preview, policies, FinOps, human approval, then a pull request or a rejection" width="100%">
  </picture>
</p>

*Animated walkthrough of the request flow (the diagram plays on its own; the narration is in English). Full-resolution video, 80 s: [request-flow.en.mp4](docs/media/request-flow.en.mp4), also available [in Portuguese](docs/media/request-flow.pt-BR.mp4). Generated with Archify's story feature from the same diagram.*

One backend process holds all modules (no microservices): `catalog`, `terraform`, `policy`, `finops`, `reviewer`, `ai_gateway`, `providers`, `workflow`, `pipeline`, `github`, `mcp_server`. Prose: [docs/architecture.md](docs/architecture.md).

Six interactive diagrams (generated with Archify from the code) live in [docs/architecture/](docs/architecture/): system architecture, infrastructure request flow, AI Gateway, Terraform review, MCP, and a **future** AWS deployment reference (not built). They are standalone HTML files: clone the repo and open them in a browser (GitHub only displays their source). See [docs/architecture/README.md](docs/architecture/README.md).

```mermaid
flowchart LR
  UI[React portal] -->|HTTP| API[FastAPI platform API]
  MCP[MCP server stdio] --> GW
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

### Request flow

1. Validate input (size, secrets redacted, injection screened) → 2. AI Gateway interprets into a typed `Intent` → 3. catalog accepts only approved modules and parameters → 4. render Terraform → 5. validate → 6. build a plan-shaped preview and run Rego policies → 7. FinOps estimate → 8. risk + explanation → 9. `Rejected` (policy block) / `Awaiting Approval` (human needed) / `Approved` (clean, low criticality) → 10. `Completed` (PR attempted if configured). Every transition and AI call is audited.

## Technologies

Python 3.13, FastAPI, SQLAlchemy 2, Pydantic 2, PostgreSQL 16 (SQLite for tests), pytest, ruff, mypy · React 19, TypeScript, Vite, Vitest, i18next · OPA/Rego, Conftest · Terraform (AWS provider `~> 6.0`) · MCP SDK 2.x · Docker Compose, Prometheus, Grafana, OpenTelemetry · GitHub Actions, Trivy, Checkov, Gitleaks.

## Project structure

```
backend/app/        FastAPI app and modules (catalog, terraform, policy, finops, reviewer, ai_gateway, ...)
backend/tests/      pytest suites
frontend/           React + TypeScript + Vite + Vitest (src/i18n holds the pt-BR and en catalogs)
policies/rego/      the only policy source (main.rego); policies/tests/ its unit tests
infra/terraform/    approved modules: s3, sqs
examples/           request examples and Terraform plan fixtures
docs/               architecture, security, AI governance, FinOps, MCP, operations; docs/architecture/ diagrams
ops/                Prometheus and Grafana provisioning
PRODUCT.md, DESIGN.md   product context and design system
```

## Prerequisites

Docker 24+ with Compose v2, about 4 GB free RAM, 2 CPUs and 3 GB disk. No AWS account, Bedrock access or API keys are needed. For development without Docker: Python 3.13 + [uv](https://docs.astral.sh/uv/), Node 20+, [OPA](https://www.openpolicyagent.org/), and optionally Terraform and Conftest.

## Run with Docker Compose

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

Demo users (switch in the portal sidebar): `alice` (developer, payments), `bob` (approver, payments), `carol` (developer, data), `dave` (approver, data). Try `examples/requests/`, or the plan reviewer with `examples/terraform-plans/`.

## Language

The portal is available in Portuguese (pt-BR) and English. On the first visit it uses the browser language (pt-* → pt-BR, en-* → English, anything else → pt-BR). The selector in the sidebar saves your explicit choice in `localStorage`, and the open page and form text are kept when you switch. API identifiers (states, policy codes, resource types, MCP tool names) are never translated. Amounts stay in USD in both languages.

## Environment variables

Copy `.env.example` to `.env` (never commit `.env`). Main variables:

| Variable | Purpose | Default |
|---|---|---|
| `DATABASE_URL` | SQLAlchemy URL | SQLite file / PostgreSQL in Compose |
| `AUTH_MODE` | only `demo` is implemented; other values hide the demo endpoints | `demo` |
| `OPA_BIN` | path to the `opa` binary | `opa` |
| `TERRAFORM_VALIDATE` | run real `terraform init/validate` per request (re-downloads the provider each time) | `false` |
| `AI_MODEL_CHAIN`, `AI_ALLOWED_MODELS`, `AI_MODEL_PRICES` | model fallback chain, allowlist, optional USD prices | local deterministic model |
| `BEDROCK_ENABLED`, `BEDROCK_REGION` | optional Bedrock; needs AWS credentials from the default chain. **Requires credentials; untested** | off |
| `GITHUB_APP_ID`, `GITHUB_INSTALLATION_ID`, `GITHUB_APP_PRIVATE_KEY`, `GITHUB_ALLOWED_REPOS` | optional GitHub App PRs. **Requires credentials; untested** | unset |
| `POSTGRES_PASSWORD`, `GRAFANA_ADMIN_PASSWORD` | local Compose only | local-dev values |

Bedrock: `uv sync --extra bedrock`, then set the variables above. Never put keys in files; use an IAM role or the AWS default credential chain. GitHub App PRs are never merged and only target `cloudpilot/*` branches under `infra/terraform/stacks/`.

## Tests

```bash
cd backend  && uv sync && uv run ruff check . && uv run mypy app && uv run pytest -q   # SQLite by default
cd frontend && npm ci && npm run lint && npm run typecheck && npm test && npm run build
opa fmt --fail policies && opa check --strict policies/rego && opa test policies/rego policies/tests
```

Set `TEST_DATABASE_URL=postgresql+psycopg://...` to run the backend suite on PostgreSQL (CI does; one concurrency test only runs there). Terraform-dependent tests skip when `terraform` is not installed. The Bedrock and GitHub tests use a stub client and a mock transport: they exercise our code paths, **not** the real services.

## CI/CD

GitHub Actions (`.github/workflows`): **CI** (backend on PostgreSQL, frontend, policies + Terraform, Docker build + smoke test) and **Security** (Gitleaks, Trivy filesystem + images, Checkov, pip-audit, npm audit; also weekly). Actions are pinned to full commit SHAs, permissions are `contents: read`, nothing is deployed or pushed to a registry. Dependabot updates weekly.

## Security

Catalog allowlist + `extra="forbid"` parameters + Rego + human approval. The policy engine fails closed. Secrets are redacted before any model call. Team isolation returns 404 for foreign resources. Only an approver of the same team (not the requester), or the policy engine on a clean review, can move a request to `Approved`, and a compare-and-set update guarantees a single winner under concurrency. Details: [docs/security.md](docs/security.md), [SECURITY.md](SECURITY.md).

## AI Gateway, Terraform, policies, reviewer, FinOps, MCP, observability

- **AI Gateway:** [docs/ai-governance.md](docs/ai-governance.md). The gateway timeout is derived from the Bedrock network timeouts; unexpected provider errors are recorded as failures, never as success.
- **Terraform:** versioned modules with validated variables, kept in sync with `catalog.py` by a drift test. No `terraform apply`.
- **Policies:** `policies/rego/main.rego` (encryption, public exposure, IAM wildcards, open security groups, tags, regions, destructive/critical/production changes, cost). Every rule has a test, and a test keeps the Python critical-type list equal to the Rego one.
- **Terraform PR Reviewer:** parses `terraform show -json`, labels the source (*fixture*, *user-supplied plan*, *synthetic preview*) and lists what is unavailable.
- **FinOps:** [docs/finops.md](docs/finops.md). The budget is summed in SQL over `Completed` requests; **it is not a hard cap**, so concurrent submissions can exceed it.
- **MCP:** [docs/mcp.md](docs/mcp.md).
- **Accessibility:** [docs/accessibility.md](docs/accessibility.md). axe-clean in a real browser; **no screen reader was tested**.
- **Not verified against real services:** Bedrock, the GitHub App and sustained multi-worker load; see [docs/operations.md](docs/operations.md#not-verified-against-real-services).
- **Observability / SLOs:** [docs/operations.md](docs/operations.md).

## Limitations

Demo identity; demonstration prices; synthetic preview plans (no AWS access to produce real plans); in-memory rate limiting (single process, not verified with several workers); tables created with `create_all` (no migrations); local-provider interpretation is rule-based (pt-BR/English patterns); the budget check is not atomic; `TERRAFORM_VALIDATE=true` re-downloads the AWS provider on every call. Bedrock, the GitHub App, load with several Uvicorn workers, real billing data and any AWS deployment are **unverified**. Accessibility was reviewed in code and by rendering at three widths; it has not been tested with a screen reader or an automated axe run.

## Roadmap (planned, not built)

OIDC; Backstage plugin; real `terraform plan` in a sandboxed pipeline with GitHub OIDC → AWS role; Infracost ingestion; Step Functions for durable approvals; ECS Fargate deployment; remote authenticated MCP transport; Alembic migrations; atomic budget reservation; more modules (SNS, DynamoDB, RDS, Lambda, IAM, SG).

## License

Licensed under the [Apache License, Version 2.0](LICENSE) (see also [NOTICE](NOTICE)). Contributions are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).
