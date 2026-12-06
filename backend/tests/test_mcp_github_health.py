import asyncio
import base64
import json

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import select

from app import github
from app.config import get_settings
from app.mcp_server import build_server
from app.models import AuditLog, Request
from tests.conftest import auth
from tests.test_api_workflow import SQS_TEXT

TOOLS = {"get_service_catalog", "get_terraform_modules", "validate_terraform", "generate_terraform_preview",
         "estimate_infrastructure_cost", "analyze_iam_policy", "evaluate_security_policies", "get_deployment_status",
         "get_cloud_compliance_status", "create_pull_request"}
SQS = {"module_id": "aws-sqs-queue", "params": {"name": "payments-queue", "message_retention_days": 14},
       "application": "payments-api"}


def call(server, name, args=None):
    res = asyncio.run(server.call_tool(name, args or {}))
    if getattr(res, "is_error", False) or getattr(res, "isError", False):
        raise RuntimeError(res.content[0].text)
    return res.structured_content


def test_all_required_tools_are_exposed():
    names = {t.name for t in asyncio.run(build_server("alice", "mcp-readonly").list_tools())}
    assert names == TOOLS


def test_tools_have_typed_input_schemas():
    tools = {t.name: t for t in asyncio.run(build_server("alice", "mcp-readonly").list_tools())}
    props = tools["generate_terraform_preview"].input_schema["properties"]
    assert set(props) >= {"module_id", "params", "application", "environment", "region"}
    assert props["environment"]["enum"] == ["dev", "staging", "prod"]


def test_catalog_and_module_tools():
    s = build_server("alice", "mcp-readonly")
    cat = call(s, "get_service_catalog")
    assert {m["id"] for m in cat["modules"]} == {"aws-sqs-queue", "aws-s3-bucket"} and "payments-api" in cat["applications"]
    mod = call(s, "get_terraform_modules", {"module_id": "aws-sqs-queue"})["modules"][0]
    assert mod["parameters"]["properties"]["message_retention_days"]["maximum"] == 14


def test_preview_validate_estimate_and_policy_tools():
    s = build_server("alice", "mcp-readonly")
    prev = call(s, "generate_terraform_preview", SQS)
    assert prev["module"] == "aws-sqs-queue@1.0.0" and any(p.endswith("main.tf") for p in prev["files"])
    assert call(s, "validate_terraform", SQS)["validation"]["status"] == "skipped"
    est = call(s, "estimate_infrastructure_cost", SQS)
    assert est["source"] == "demo-fixture" and est["complete"] is True
    ev = call(s, "evaluate_security_policies", SQS)
    assert ev["status"] == "auto_approved"
    assert call(s, "evaluate_security_policies", {"fixture": "s3-public-bad"})["status"] == "blocked"


def test_unapproved_input_is_rejected_by_tools():
    s = build_server("alice", "mcp-readonly")
    with pytest.raises(Exception, match="(?i)not in the approved catalog|parameters rejected"):
        call(s, "generate_terraform_preview", {**SQS, "module_id": "aws-ec2"})
    with pytest.raises(Exception, match="(?i)parameters rejected"):
        call(s, "generate_terraform_preview", {**SQS, "params": {"name": "q1", "kms_key_id": "x"}})
    with pytest.raises(Exception, match="(?i)application not found"):
        call(s, "generate_terraform_preview", {**SQS, "application": "etl-pipeline"})  # another team's app


def test_iam_policy_analysis():
    s = build_server("alice", "mcp-readonly")
    bad = call(s, "analyze_iam_policy", {"policy_json": json.dumps({"Statement": [{"Effect": "Allow", "Action": "*", "Resource": "*"}]})})
    assert [v["code"] for v in bad["violations"]] == ["CP-IAM-001"]
    ok = call(s, "analyze_iam_policy", {"policy_json": json.dumps({"Statement": [{"Effect": "Allow", "Action": "sqs:SendMessage", "Resource": "arn:aws:sqs:us-east-1:1:q"}]})})
    assert ok["violations"] == [] and ok["approvals"] == []
    with pytest.raises(Exception, match="not valid JSON"):
        call(s, "analyze_iam_policy", {"policy_json": "{nope"})


def test_unavailable_integrations_are_reported_not_invented(submit):
    rid = submit("alice", SQS_TEXT).json()["id"]
    s = build_server("alice", "mcp-readonly")
    st = call(s, "get_deployment_status", {"request_id": rid})
    assert st["state"] == "Completed" and st["deployment"]["status"] == "unavailable"
    comp = call(s, "get_cloud_compliance_status")
    assert comp["available"] is False


def test_read_agent_cannot_create_pull_requests_and_denial_is_audited(submit, db):
    rid = submit("alice", SQS_TEXT).json()["id"]
    s = build_server("alice", "mcp-readonly")
    with pytest.raises(Exception, match="not authorized"):
        call(s, "create_pull_request", {"request_id": rid})
    denied = db.scalars(select(AuditLog).where(AuditLog.action == "mcp.create_pull_request", AuditLog.outcome == "denied")).all()
    assert len(denied) == 1 and denied[0].actor == "alice"


def test_pr_writer_cannot_use_other_tools():
    s = build_server("alice", "mcp-pr-writer")
    with pytest.raises(Exception, match="not authorized"):
        call(s, "generate_terraform_preview", SQS)


def test_pr_tool_reports_unavailable_without_credentials_and_needs_completed(submit, db):
    rid = submit("alice", SQS_TEXT).json()["id"]
    s = build_server("alice", "mcp-pr-writer")
    assert call(s, "create_pull_request", {"request_id": rid})["status"] == "unavailable"
    bad = db.scalar(select(Request).where(Request.id == rid))
    bad.state = "Draft"
    db.commit()
    with pytest.raises(Exception, match="only Completed"):
        call(s, "create_pull_request", {"request_id": rid})


def test_mcp_tools_respect_team_isolation(submit):
    rid = submit("alice", SQS_TEXT).json()["id"]
    with pytest.raises(Exception, match="request not found"):
        call(build_server("carol", "mcp-readonly"), "get_deployment_status", {"request_id": rid})


def test_unknown_identity_is_denied():
    with pytest.raises(Exception, match="unknown identity"):
        call(build_server("mallory", "mcp-readonly"), "get_service_catalog")
    with pytest.raises(Exception, match="unknown identity"):
        call(build_server("alice", "not-an-agent"), "get_service_catalog")


def test_successful_calls_are_audited(db):
    call(build_server("alice", "mcp-readonly"), "get_service_catalog")
    a = db.scalars(select(AuditLog).where(AuditLog.action == "mcp.get_service_catalog")).one()
    assert a.outcome == "ok" and a.resource == "mcp-readonly"


# ---- GitHub App integration (mock transport; never talks to GitHub) ----
@pytest.fixture
def gh_env(monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    for k, v in {"GITHUB_APP_ID": "1", "GITHUB_INSTALLATION_ID": "2", "GITHUB_APP_PRIVATE_KEY": key,
                 "GITHUB_ALLOWED_REPOS": "acme/infra"}.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def mock_client(calls):
    def handler(req: httpx.Request) -> httpx.Response:
        calls.append((req.method, req.url.path, json.loads(req.content) if req.content else None))
        p = req.url.path
        if p.endswith("/access_tokens"):
            return httpx.Response(201, json={"token": "ghs_test"})
        if "/git/ref/heads/main" in p:
            return httpx.Response(200, json={"object": {"sha": "abc"}})
        if p.endswith("/git/refs"):
            return httpx.Response(201, json={})
        if "/contents/" in p:
            return httpx.Response(201, json={})
        if p.endswith("/pulls"):
            return httpx.Response(201, json={"html_url": "https://github.com/acme/infra/pull/7", "number": 7})
        return httpx.Response(404)
    return httpx.Client(transport=httpx.MockTransport(handler))


FILES = {"infra/terraform/stacks/app/q/main.tf": "module {}\n"}


def test_pr_unavailable_without_credentials():
    r = github.create_pull_request(repo="acme/infra", branch="cloudpilot/x", files=FILES, title="t", body="b")
    assert r["status"] == "unavailable"


def test_pr_flow_uses_branch_never_base_and_never_merges(gh_env):
    calls = []
    r = github.create_pull_request(repo="acme/infra", branch="cloudpilot/abc-sqs", files=FILES, title="t", body="b", client=mock_client(calls))
    assert r == {"status": "created", "url": "https://github.com/acme/infra/pull/7", "number": 7, "branch": "cloudpilot/abc-sqs"}
    token_req = calls[0]
    assert token_req[2]["repositories"] == ["infra"] and token_req[2]["permissions"] == {"contents": "write", "pull_requests": "write"}
    puts = [c for c in calls if c[0] == "PUT"]
    assert puts and all(c[2]["branch"] == "cloudpilot/abc-sqs" for c in puts)
    assert base64.b64decode(puts[0][2]["content"]) == b"module {}\n"
    assert not any("merge" in c[1] for c in calls) and next(c for c in calls if c[1].endswith("/pulls"))[2]["base"] == "main"


@pytest.mark.parametrize("kw,msg", [
    ({"repo": "evil/repo"}, "GITHUB_ALLOWED_REPOS"),
    ({"branch": "main"}, "cloudpilot/"),
    ({"branch": "feature/x"}, "cloudpilot/"),
    ({"files": {"infra/terraform/stacks/../../../.github/workflows/x.yml": "x"}}, "outside"),
    ({"files": {".github/workflows/x.yml": "x"}}, "outside"),
])
def test_pr_guards(gh_env, kw, msg):
    args = {"repo": "acme/infra", "branch": "cloudpilot/x", "files": FILES, "title": "t", "body": "b", **kw}
    calls = []
    with pytest.raises(github.GitHubError, match=msg):
        github.create_pull_request(**args, client=mock_client(calls))
    assert calls == []  # refused before any request


# ---- health / observability ----
def test_health_ready_metrics_and_correlation(client):
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").json() == {"status": "ready"}
    r = client.get("/api/me", headers={**auth("alice"), "x-correlation-id": "cid-123"})
    assert r.headers["x-correlation-id"] == "cid-123" and r.json()["auth"].startswith("demo identity")
    assert client.get("/healthz").headers["x-correlation-id"]
    m = client.get("/metrics").text
    assert "cp_http_requests_total" in m and 'route="/api/me"' in m


def test_readyz_fails_when_policy_engine_missing(client, monkeypatch):
    monkeypatch.setenv("OPA_BIN", "/nonexistent/opa")
    get_settings.cache_clear()
    assert client.get("/readyz").status_code == 503
    get_settings.cache_clear()


def test_non_demo_auth_mode_is_refused(client, monkeypatch):
    monkeypatch.setenv("AUTH_MODE", "oidc")
    get_settings.cache_clear()
    assert client.get("/api/me", headers=auth("alice")).status_code == 501
    get_settings.cache_clear()
