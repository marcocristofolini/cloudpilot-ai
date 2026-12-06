"""GitHub App integration: short-lived installation tokens, allowlisted repo, cloudpilot/* branches.

Never merges and never writes to the base branch. If credentials are absent, PR creation reports
itself unavailable. Not exercised against real GitHub in this build (unit-tested with a mock transport).
"""

import base64
import time
from typing import Any

import httpx
import jwt

from app.config import Settings, get_settings
from app.observability import PULL_REQUESTS

API = "https://api.github.com"
BRANCH_PREFIX = "cloudpilot/"
PATH_PREFIX = "infra/terraform/stacks/"


class GitHubError(Exception):
    pass


def configured(s: Settings | None = None) -> bool:
    s = s or get_settings()
    return all([s.github_app_id, s.github_installation_id, s.github_private_key, s.github_allowed_repos])


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28"}


def _installation_token(c: httpx.Client, s: Settings, repo_name: str) -> str:
    now = int(time.time())
    app_jwt = jwt.encode({"iat": now - 60, "exp": now + 540, "iss": s.github_app_id},
                         s.github_private_key.replace("\\n", "\n"), algorithm="RS256")
    r = c.post(f"{API}/app/installations/{s.github_installation_id}/access_tokens", headers=_headers(app_jwt),
               json={"repositories": [repo_name], "permissions": {"contents": "write", "pull_requests": "write"}})
    if r.status_code != 201:
        raise GitHubError(f"installation token request failed: HTTP {r.status_code}")
    return str(r.json()["token"])


def create_pull_request(*, repo: str, branch: str, files: dict[str, str], title: str, body: str,
                        client: httpx.Client | None = None) -> dict[str, Any]:
    s = get_settings()
    if not configured(s):
        PULL_REQUESTS.labels("unavailable").inc()
        return {"status": "unavailable", "reason": "GitHub App credentials are not configured in this environment"}
    if repo not in s.github_allowed_repos:
        PULL_REQUESTS.labels("denied").inc()
        raise GitHubError(f"repository {repo!r} is not in GITHUB_ALLOWED_REPOS")
    if not branch.startswith(BRANCH_PREFIX) or branch == s.github_base_branch:
        raise GitHubError(f"branch must start with {BRANCH_PREFIX!r}")
    for p in files:
        if not p.startswith(PATH_PREFIX) or ".." in p.split("/"):
            raise GitHubError(f"path {p!r} is outside {PATH_PREFIX}")
    c = client or httpx.Client(timeout=15)
    try:
        token = _installation_token(c, s, repo.split("/")[1])
        h = _headers(token)
        ref = c.get(f"{API}/repos/{repo}/git/ref/heads/{s.github_base_branch}", headers=h)
        ref.raise_for_status()
        c.post(f"{API}/repos/{repo}/git/refs", headers=h,
               json={"ref": f"refs/heads/{branch}", "sha": ref.json()["object"]["sha"]}).raise_for_status()
        for path, content in files.items():
            c.put(f"{API}/repos/{repo}/contents/{path}", headers=h,
                  json={"message": f"cloudpilot: add {path}", "branch": branch,
                        "content": base64.b64encode(content.encode()).decode()}).raise_for_status()
        pr = c.post(f"{API}/repos/{repo}/pulls", headers=h,
                    json={"title": title, "head": branch, "base": s.github_base_branch, "body": body})
        pr.raise_for_status()
    except httpx.HTTPError as e:
        PULL_REQUESTS.labels("error").inc()
        raise GitHubError(f"GitHub request failed: {e}") from e
    PULL_REQUESTS.labels("created").inc()
    data = pr.json()
    return {"status": "created", "url": data["html_url"], "number": data["number"], "branch": branch}


def build_pr_body(req: Any) -> str:
    """Markdown body with the evidence a reviewer needs. `req` is a Request row."""
    review, fin = req.review or {}, req.finops or {}
    viol = review.get("violations", []) + review.get("approvals", [])
    findings = "\n".join(f"- `{f['code']}` ({f['severity']}) {f['resource']}: {f['message']}" for f in viol) or "- none"
    files = "\n".join(f"- `{p}`" for p in (req.files or {}))
    needs = ", ".join(a["kind"] for a in review.get("approvals_required", [])) or "none (clean review)"
    return (
        f"## CloudPilot request `{req.id}`\n\n> {req.text}\n\n"
        f"**Module:** `{req.module_id}` v{req.module_version}  \n"
        f"**Environment / region:** {req.environment} / {req.region}  \n"
        f"**Risk:** {review.get('risk')}  \n**Review status:** {review.get('status')} "
        f"(source: {review.get('source')})  \n**Approvals required:** {needs}\n\n"
        f"### Generated files\n{files}\n\n### Policy results\n{findings}\n\n"
        f"### Cost (demonstration estimate, not AWS pricing)\n"
        f"Monthly increase: US$ {fin.get('monthly_increase_usd')} — complete: {fin.get('complete')}\n\n"
        f"### Explanation\n{review.get('explanation')}\n\n"
        "_No `terraform apply` was run and nothing was provisioned. Merge only after human review._\n"
    )
