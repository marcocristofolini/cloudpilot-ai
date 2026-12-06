# Security

## Controls in this repository
- **Demo identity only** — `AUTH_MODE` other than `demo` returns 501. Do not expose this build to untrusted networks.
- **Team isolation** — every request/audit/usage query is scoped by team; foreign and missing resources both return 404. Tests: `test_team_isolation`, MCP isolation tests.
- **Authorization** — approvers only, same team, never the requester; agents can never approve (`workflow.transition`); the policy engine can auto-approve only a clean review.
- **Catalog as allowlist** — unknown modules and parameters are rejected; secure settings (public access block, encryption, tags) are not parameters.
- **Policies are code, not model output** — Rego, unit-tested; the engine fails closed.
- **Secrets** — redacted before model calls, storage and audit; `.gitignore`/`.dockerignore` exclude `.env`; no AWS keys anywhere; Gitleaks scans full history in CI (one narrow allowlist for a fake test key in `.gitleaks.toml`).
- **GitHub** — GitHub App installation tokens (short-lived, repo-scoped); allowlisted repo; `cloudpilot/*` branches only; paths limited to `infra/terraform/stacks/`; never merges. Not exercised against real GitHub.
- **Containers** — non-root, read-only filesystem, `cap_drop: ALL`, `no-new-privileges`, pinned image tags, ports bound to 127.0.0.1, nginx security headers.
- **CI** — `contents: read`, Actions pinned to commit SHAs, no `pull_request_target`, no cloud secrets, no registry pushes, no deploys.
- **Suppressions** (all documented inline): four Checkov S3 checks and Trivy `AWS-0132` (customer-managed KMS keys, access logging, replication, notifications are deliberately not enforced in the MVP module).

## Known gaps
No real authentication/SSO; in-memory rate limiting; no DB migrations; injection screening is pattern-based; Bedrock and GitHub paths untested against real services; no TLS termination in compose (local only).

## Future AWS identity model (not built)
GitHub Actions → AWS via OIDC. Trust policy conditions on `token.actions.githubusercontent.com:sub` restricted to `repo:<owner>/<repo>:environment:<env>` (or a specific branch ref) and `aud = sts.amazonaws.com`; separate roles per environment (plan-only read role for PRs, none for apply in CloudPilot); no static access keys.
