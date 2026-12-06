# CloudPilot AI — project notes for Claude Code

Purpose: portfolio-grade Internal Developer Platform. Honesty rule: never describe planned or stubbed integrations as working; label demo data as demo.

## Layout
`backend/app` (single FastAPI process; modules: catalog, terraform, policy, finops, reviewer, ai_gateway, providers, workflow, pipeline, github, mcp_server), `backend/tests`,
`frontend/` (React+TS+Vite+Vitest), `policies/rego` + `policies/tests`, `infra/terraform/modules/{s3,sqs}`, `examples/{requests,terraform-plans}`, `docs/`, `ops/`.

## Commands
- Backend: `cd backend && uv sync && uv run ruff check . && uv run mypy app && uv run pytest -q` (SQLite default; `TEST_DATABASE_URL` for Postgres)
- Frontend: `cd frontend && npm ci && npm run lint && npm run typecheck && npm test && npm run build`
- Policies: `opa fmt --fail policies && opa check --strict policies/rego && opa test policies/rego policies/tests`
- Terraform: `terraform fmt -check -recursive infra`; init/validate per module
- Stack: `docker compose up --build` then `scripts/smoke.sh`

## Decisions that must not be undone
- The LLM never decides security: catalog allowlist + `extra="forbid"` params + Rego + human approval. Secure settings are never model-controllable parameters.
- Policies live only in `policies/rego/main.rego`; every rule needs a test in `policies/tests`. Python reads the same rules via `opa eval`. Engine failure = fail closed.
- Missing price data is `unpriced` / `complete:false`, never 0. All prices are demo values labelled `demo-fixture`.
- Only a human approver (same team, not the requester) or the policy engine on a clean review may move a request to `Approved`.
- `Completed` ≠ deployed. No `terraform apply`, no AWS resources, no auto-merge.
- Auth is demo-only (`Bearer demo:<user>`); `current_user` is the OIDC seam.
- Terraform module variables and `catalog.py` params must stay in sync (drift test in `test_catalog_terraform.py`).
- GitHub Actions are pinned to full SHAs; resolve them via `gh api repos/<o>/<r>/commits/<tag>`, never guess. Keep workflow permissions at `contents: read`.
- MCP SDK is 2.x (`mcp.server.mcpserver.MCPServer`, `ToolError` for expected rejections). ESLint is pinned to 9 (jsx-a11y does not support 10 yet).
