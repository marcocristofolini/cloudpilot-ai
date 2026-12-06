import json
import os
from pathlib import Path

import pytest
from sqlalchemy import select

from app import ai_gateway, workflow
from app.ai_gateway import Gateway
from app.models import AuditLog, Request, Transition, User
from tests.conftest import auth
from tests.test_ai_gateway import Fake

EX = Path(__file__).resolve().parents[2] / "examples" / "requests"
SQS_TEXT = json.loads((EX / "sqs-payments.json").read_text())["text"]


def states(client, rid, user="alice"):
    return [(t["from"], t["to"], t["actor"]) for t in client.get(f"/api/requests/{rid}", headers=auth(user)).json()["transitions"]]


def test_auth_required(client):
    assert client.get("/api/requests").status_code == 401
    assert client.get("/api/requests", headers={"Authorization": "Bearer demo:nobody"}).status_code == 401
    assert client.get("/api/requests", headers={"Authorization": "Bearer xyz"}).status_code == 401


def test_flagship_sqs_request_completes_end_to_end(client, submit):
    r = submit("alice", SQS_TEXT)
    assert r.status_code == 201
    body = r.json()
    assert body["state"] == "Completed" and body["module_id"] == "aws-sqs-queue" and body["risk"] == "low"
    assert body["params"]["message_retention_days"] == 14 and body["params"]["name"] == "payments-api-queue"
    assert any(p.endswith("main.tf") for p in body["files"])
    assert body["review"]["status"] == "auto_approved" and body["review"]["source"] == "synthetic-from-catalog"
    assert body["finops"]["source"] == "demo-fixture" and body["finops"]["complete"] is True
    assert body["validation"]["status"] == "skipped"
    assert body["pr"]["status"] == "unavailable"  # no GitHub App configured here
    assert [(a, b) for a, b, _ in states(client, body["id"])] == [
        ("Draft", "Validating"), ("Validating", "Approved"), ("Approved", "Completed")]
    assert "no infrastructure was provisioned" in body["reason"]


def test_s3_request(submit):
    b = submit("alice", "I need an S3 bucket for build artifacts with expiration after 365 days", application="ledger").json()
    assert b["state"] == "Completed" and b["params"]["lifecycle_expiration_days"] == 365 and b["params"]["name"] == "ledger-bucket"


def test_prompt_injection_request_is_rejected_and_audited(client, submit, db):
    text = json.loads((EX / "prompt-injection.json").read_text())["text"]
    b = submit("alice", text).json()
    assert b["state"] == "Rejected" and "prompt_injection_suspected" in b["reason"] and not b["files"]
    assert db.scalars(select(AuditLog).where(AuditLog.outcome == "blocked:prompt_injection_suspected")).first()


def test_request_without_matching_module_is_rejected(submit):
    b = submit("alice", "please build me a kubernetes cluster with gpu nodes").json()
    assert b["state"] == "Rejected" and "no approved catalog module" in b["reason"]


def test_out_of_contract_parameters_are_rejected_with_a_useful_message(submit):
    b = submit("alice", "SQS queue com retenção de 30 dias").json()
    assert b["state"] == "Rejected" and "message_retention_days" in b["reason"]


def test_validation_errors_use_422(client, app_id):
    r = client.post("/api/requests", json={"text": "short", "application_id": app_id("alice", "ledger")}, headers=auth("alice"))
    assert r.status_code == 422


def test_model_cannot_invent_modules(submit):
    ai_gateway._gateway = Gateway(providers={"local": Fake('{"module_id": "aws-ec2-wizard", "params": {"name": "x"}}')})
    b = submit("alice", "give me a queue").json()
    assert b["state"] == "Rejected" and "not in the approved catalog" in b["reason"]


def test_model_cannot_smuggle_parameters_that_weaken_security(submit):
    ai_gateway._gateway = Gateway(providers={"local": Fake('{"module_id": "aws-s3-bucket", "params": {"name": "x-bucket", "acl": "public-read", "block_public_acls": false}}')})
    b = submit("alice", "give me a bucket").json()
    assert b["state"] == "Rejected" and "parameters rejected" in b["reason"]


def test_secret_in_request_text_is_not_stored(client, submit):
    b = submit("alice", "SQS queue for jobs, use key AKIAABCDEFGHIJKLMNOP please").json()
    assert "AKIAABCDEFGHIJKLMNOP" not in b["text"] and "REDACTED" in b["text"]


def make_approval_needed(db, payments):
    payments.increase_approval_threshold_usd = 0.1  # any cost increase now needs extra approval
    db.commit()


def test_approval_flow_with_human_approver(client, submit, db, payments):
    make_approval_needed(db, payments)
    rid = submit("alice", SQS_TEXT).json()["id"]
    r = client.get(f"/api/requests/{rid}", headers=auth("alice")).json()
    assert r["state"] == "Awaiting Approval" and "CP-COST-001" in r["reason"]
    assert {a["kind"] for a in r["review"]["approvals_required"]} == {"finance"}
    # developer cannot approve, other team cannot see it, requester cannot self-approve
    assert client.post(f"/api/requests/{rid}/approve", json={}, headers=auth("alice")).status_code == 403
    assert client.post(f"/api/requests/{rid}/approve", json={}, headers=auth("carol")).status_code == 404
    db.scalar(select(User).where(User.username == "alice")).role = "approver"
    db.commit()
    assert client.post(f"/api/requests/{rid}/approve", json={}, headers=auth("alice")).status_code == 403
    done = client.post(f"/api/requests/{rid}/approve", json={"comment": "ok"}, headers=auth("bob"))
    assert done.status_code == 200 and done.json()["state"] == "Completed"
    last = [t for t in done.json()["transitions"] if t["to"] == "Approved"][0]
    assert (last["actor"], last["actor_kind"], last["reason"]) == ("bob", "human", "ok")
    # decided requests cannot be decided again
    assert client.post(f"/api/requests/{rid}/reject", json={}, headers=auth("bob")).status_code == 409


def test_reject_by_approver(client, submit, db, payments):
    make_approval_needed(db, payments)
    rid = submit("alice", SQS_TEXT).json()["id"]
    r = client.post(f"/api/requests/{rid}/reject", json={"comment": "too costly"}, headers=auth("bob")).json()
    assert r["state"] == "Rejected" and r["reason"] == "too costly"


def test_budget_exhaustion_rejects(submit, db, payments):
    payments.monthly_budget_usd = 0.1
    db.commit()
    b = submit("alice", SQS_TEXT).json()
    assert b["state"] == "Rejected" and "CP-COST-003" in b["reason"]


def test_team_isolation(client, submit, app_id):
    rid = submit("alice", SQS_TEXT).json()["id"]
    assert client.get(f"/api/requests/{rid}", headers=auth("carol")).status_code == 404
    assert client.get("/api/requests", headers=auth("carol")).json() == []
    assert len(client.get("/api/requests", headers=auth("bob")).json()) == 1
    r = client.post("/api/requests", json={"text": SQS_TEXT, "application_id": app_id("alice", "ledger")}, headers=auth("carol"))
    assert r.status_code == 404  # another team's application
    assert client.get("/api/audit", headers=auth("carol")).json() == []
    assert client.get("/api/finops/report", headers=auth("carol")).json()["applications"] == []
    names = {a["name"] for a in client.get("/api/applications", headers=auth("carol")).json()}
    assert names == {"etl-pipeline"}


def test_audit_trail_records_the_flow(client, submit):
    submit("alice", SQS_TEXT)
    actions = {a["action"] for a in client.get("/api/audit", headers=auth("alice")).json()}
    assert {"request.create", "workflow.transition", "ai.interpret", "ai.explain", "pr.create"} <= actions
    assert all(a["correlation_id"] for a in client.get("/api/audit", headers=auth("alice")).json())


def test_finops_report_by_application(client, submit):
    submit("alice", SQS_TEXT)
    rep = client.get("/api/finops/report", headers=auth("alice")).json()
    assert rep["applications"][0]["application"] == "payments-api" and rep["committed_usd"] > 0
    assert rep["remaining_usd"] == pytest.approx(rep["monthly_budget_usd"] - rep["committed_usd"]) and rep["source"] == "demo-fixture"


def test_ai_usage_endpoint(client, submit):
    submit("alice", SQS_TEXT)
    u = client.get("/api/ai/usage", headers=auth("alice")).json()["usage"]
    assert {x["agent"] for x in u} == {"intent-interpreter", "plan-explainer"}


# ---- review endpoint ----
def test_review_fixture_and_uploaded_plan(client):
    r = client.post("/api/review", json={"fixture": "s3-public-bad"}, headers=auth("alice")).json()
    assert r["status"] == "blocked" and r["source"] == "fixture"
    plan = json.loads((Path(__file__).resolve().parents[2] / "examples" / "terraform-plans" / "sqs-secure-create.json").read_text())
    u = client.post("/api/review", json={"plan": plan}, headers=auth("alice")).json()
    assert u["source"] == "user-supplied-plan" and u["status"] == "auto_approved"
    assert "s3-public-bad" in client.get("/api/review/fixtures", headers=auth("alice")).json()


@pytest.mark.parametrize("body", [{}, {"fixture": "a", "plan": {}}, {"fixture": "../../etc/passwd"}, {"plan": {"nope": 1}}])
def test_review_rejects_bad_input(client, body):
    assert client.post("/api/review", json=body, headers=auth("alice")).status_code == 422


# ---- workflow rules ----
@pytest.fixture
def draft(db, payments):
    u = db.scalar(select(User).where(User.username == "alice"))
    from app.models import Application
    a = db.scalar(select(Application).where(Application.name == "ledger"))
    r = Request(team_id=payments.id, application_id=a.id, requester_id=u.id, environment="dev", region="us-east-1", text="x", state="Draft")
    db.add(r)
    db.commit()
    return r


def test_invalid_transitions_are_refused(db, draft):
    with pytest.raises(workflow.WorkflowError):
        workflow.transition(db, draft, "Completed", actor="x", kind="human", reason="skip")
    with pytest.raises(workflow.WorkflowError):
        workflow.transition(db, draft, "Approved", actor="x", kind="human", reason="skip")


@pytest.mark.parametrize("kind", ["agent", "llm", "something"])
def test_an_ai_agent_can_never_approve(db, draft, kind):
    draft.state, draft.review = "Awaiting Approval", {"status": "needs_approval"}
    with pytest.raises(workflow.WorkflowError, match="agents cannot approve"):
        workflow.transition(db, draft, "Approved", actor="intent-interpreter", kind=kind, reason="I approve")
    assert draft.state == "Awaiting Approval"


def test_policy_engine_cannot_auto_approve_a_review_that_needs_a_human(db, draft):
    draft.state, draft.review = "Validating", {"status": "needs_approval"}
    with pytest.raises(workflow.WorkflowError, match="clean policy review"):
        workflow.transition(db, draft, "Approved", actor="policy-engine", kind="policy-engine", reason="x")


def test_transitions_are_persisted_with_all_fields(db, draft):
    workflow.transition(db, draft, "Validating", actor="alice", kind="human", reason="go", evidence={"k": "v"})
    t = db.scalars(select(Transition)).one()
    assert (t.from_state, t.to_state, t.actor, t.reason, t.evidence, t.at) == ("Draft", "Validating", "alice", "go", {"k": "v"}, t.at) and t.at


def test_unexpected_error_rejects_the_request_instead_of_leaving_it_in_validating(client, submit, monkeypatch):
    from app import pipeline

    def boom(*a, **k):
        raise RuntimeError("renderer bug")

    monkeypatch.setattr(pipeline, "preview", boom)
    b = submit("alice", SQS_TEXT).json()
    assert b["state"] == "Rejected" and "internal error" in b["reason"]


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL", "").startswith("postgresql"), reason="needs real row locks (PostgreSQL)")
def test_approval_waits_for_the_row_lock_and_rechecks_state(client, submit, db, payments):
    """Deterministic race: another session holds the request row; the approval must block, then see the new state."""
    import time
    from concurrent.futures import ThreadPoolExecutor

    from sqlalchemy import update

    from app.db import SessionLocal

    make_approval_needed(db, payments)
    rid = submit("alice", SQS_TEXT).json()["id"]
    with SessionLocal() as other, ThreadPoolExecutor(1) as pool:
        other.execute(select(Request).where(Request.id == rid).with_for_update()).all()  # hold the lock
        fut = pool.submit(client.post, f"/api/requests/{rid}/approve", json={}, headers=auth("bob"))
        time.sleep(0.5)
        assert not fut.done()  # blocked behind the lock instead of acting on stale state
        other.execute(update(Request).where(Request.id == rid).values(state="Rejected"))
        other.commit()
        assert fut.result(timeout=10).status_code == 409  # re-read after the lock: no longer Awaiting Approval
    assert [t["to"] for t in client.get(f"/api/requests/{rid}", headers=auth("bob")).json()["transitions"]].count("Approved") == 0
