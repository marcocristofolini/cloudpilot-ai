# Contributing to CloudPilot AI

Thanks for your interest in CloudPilot AI. Bug fixes, documentation improvements, tests, Rego policies, and catalog modules are welcome via pull requests.

## Getting started

1. Fork the repository and create a branch from `main` (for example, `fix/<topic>`, `feat/<topic>`, `docs/<topic>`, or `chore/<topic>`).
2. Make focused changes and keep commit messages in Conventional Commits format (`feat:`, `fix:`, `docs:`, `chore:`, `test:`).
3. Run the relevant checks locally before opening a pull request.

## Local checks

```bash
# Backend (SQLite by default; set TEST_DATABASE_URL for PostgreSQL)
cd backend && uv sync && uv run ruff check . && uv run mypy app && uv run pytest -q

# Frontend
cd frontend && npm ci && npm run lint && npm run typecheck && npm test && npm run build

# OPA / Rego policies
opa fmt --fail policies && opa check --strict policies/rego && opa test policies/rego policies/tests

# Terraform formatting
terraform fmt -check -recursive infra
```

For end-to-end verification with Docker Compose:

```bash
docker compose up --build
./scripts/smoke.sh
```

## Project guardrails

- **The model never decides security:** keep the catalog allowlist, `extra="forbid"` parameter schemas, fail-closed Rego policies, and human approval rules intact.
- **Single policy source:** policies live in `policies/rego/main.rego` and every rule needs tests in `policies/tests/`.
- **Catalog/Terraform parity:** keep Terraform module variables in sync with `backend/app/catalog.py` (enforced by `backend/tests/test_catalog_terraform.py`).
- **Honesty in docs:** never describe planned or stubbed integrations (e.g., Bedrock, GitHub App, OIDC) as verified against real services, and keep demo values clearly labeled.
- **GitHub Actions:** pin third-party actions to full commit SHAs and keep workflow permissions minimal (`contents: read`).
- **Secrets & vulnerabilities:** never commit `.env` files or credentials. Report security vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

## License

By submitting a contribution to this repository, you agree that your contribution will be licensed under the [Apache License, Version 2.0](LICENSE) (as defined in Section 5 of the license).
