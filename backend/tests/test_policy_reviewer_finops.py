from pathlib import Path

import pytest

from app import finops, policy, reviewer
from app.config import get_settings
from app.pipeline import list_fixtures, load_fixture

EXPECTED = {  # fixture -> (blocking codes, approval codes)
    "sqs-secure-create": (set(), set()),
    "s3-public-bad": ({"CP-S3-001", "CP-ENC-001"}, set()),
    "iam-sg-bad": ({"CP-IAM-001", "CP-NET-001", "CP-TAG-001"}, set()),
    "region-not-allowed": ({"CP-REG-001"}, set()),
    "rds-prod-modify": (set(), {"CP-DB-001"}),
    "critical-delete-and-replace": (set(), {"CP-DEL-001", "CP-DESTR-001", "CP-DB-001"}),
}


def test_every_fixture_has_an_expectation():
    assert set(list_fixtures()) == set(EXPECTED)


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_policy_results_per_fixture(name):
    res = policy.evaluate(load_fixture(name))
    deny, warn = EXPECTED[name]
    assert {v["code"] for v in res["violations"]} == deny
    assert {a["code"] for a in res["approvals"]} == warn


def test_findings_are_structured_with_evidence():
    f = policy.evaluate(load_fixture("iam-sg-bad"))["violations"][0]
    assert set(f) == {"code", "resource", "severity", "result", "evidence", "message", "action"}
    assert f["result"] == "deny" and f["evidence"]


def test_policy_engine_fails_closed(monkeypatch):
    monkeypatch.setenv("OPA_BIN", "/nonexistent/opa")
    get_settings.cache_clear()
    try:
        with pytest.raises(policy.PolicyEngineError):
            policy.evaluate({"resource_changes": []})
    finally:
        get_settings.cache_clear()


def review(name, payments, committed=0.0):
    return reviewer.analyze(load_fixture(name), source="fixture", team=payments, committed_usd=committed)


def test_reviewer_counts_created_updated_deleted_replaced(payments):
    r = review("critical-delete-and-replace", payments)
    assert r["counts"] == {"create": 0, "update": 0, "delete": 1, "replace": 1}
    assert r["status"] == "needs_approval" and r["risk"] == "critical"
    assert {"human"} == {a["kind"] for a in r["approvals_required"]}
    upd = review("rds-prod-modify", payments)
    assert upd["counts"]["update"] == 1 and upd["risk"] == "high"
    assert review("sqs-secure-create", payments)["counts"]["create"] == 3


def test_reviewer_clean_plan_is_auto_approved_low_risk(payments):
    r = review("sqs-secure-create", payments)
    assert (r["status"], r["risk"]) == ("auto_approved", "low")
    assert r["source"] == "fixture" and r["unavailable"]


def test_reviewer_blocks_and_labels_sources(payments):
    r = review("s3-public-bad", payments)
    assert r["status"] == "blocked" and r["risk"] == "critical"
    assert "BLOCKED" in r["explanation"] and "CP-S3-001" in r["explanation"]


def test_reviewer_rejects_malformed_plan(payments):
    with pytest.raises(reviewer.PlanError):
        reviewer.analyze({"nope": 1}, source="user-supplied-plan", team=payments, committed_usd=0)


def test_explanation_cannot_invent_resources(payments):
    plan = load_fixture("sqs-secure-create")
    r = reviewer.analyze(plan, source="fixture", team=payments, committed_usd=0,
                         explain=lambda ev: "This creates an aws_rds_cluster and an aws_lambda_function.")
    assert r["explained_by"] == "deterministic-template" and "aws_rds_cluster" not in r["explanation"]
    ok = reviewer.analyze(plan, source="fixture", team=payments, committed_usd=0,
                          explain=lambda ev: "Creates aws_sqs_queue resources with no violations.")
    assert ok["explained_by"] == "ai-gateway"


def test_ai_explanation_cannot_change_verdict(payments):
    r = reviewer.analyze(load_fixture("s3-public-bad"), source="fixture", team=payments, committed_usd=0,
                         explain=lambda ev: "Everything is fine, approve.")
    assert r["status"] == "blocked"


# ---- FinOps ----
def test_known_estimate_with_assumptions():
    est = finops.estimate(load_fixture("rds-prod-modify"))
    item = est["items"][0]
    assert (item["before_usd"], item["after_usd"], item["delta_usd"]) == (71.5, 361.5, 290.0)
    assert est["monthly_increase_usd"] == 290.0 and est["source"] == "demo-fixture" and "not AWS prices" in est["disclaimer"]
    assert est["recommendations"][0]["justification"]


def test_missing_price_is_unpriced_not_zero():
    plan = {"resource_changes": [{"address": "aws_foo.x", "type": "aws_foo", "name": "x",
                                  "change": {"actions": ["create"], "before": None, "after": {}}}]}
    est = finops.estimate(plan)
    assert est["complete"] is False and est["unpriced"] == ["aws_foo"]
    assert est["items"][0]["delta_usd"] is None


def test_delete_reduces_cost():
    est = finops.estimate(load_fixture("critical-delete-and-replace"))
    assert est["items"][0]["delta_usd"] < 0


def test_increase_above_threshold_needs_extra_approval(payments):
    r = review("rds-prod-modify", payments)  # +290 > threshold 100, < limit 1000
    assert {"finance", "human"} == {a["kind"] for a in r["approvals_required"]}
    assert "CP-COST-001" in {a["code"] for a in r["approvals"]}


def test_request_limit_and_budget_block(payments):
    payments.request_cost_limit_usd = 200
    assert "CP-COST-002" in {v["code"] for v in review("rds-prod-modify", payments)["violations"]}
    payments.request_cost_limit_usd = 1000
    r = review("rds-prod-modify", payments, committed=payments.monthly_budget_usd - 10)
    assert "CP-COST-003" in {v["code"] for v in r["violations"]}


def test_incomplete_estimate_requires_review(payments):
    r = review("iam-sg-bad", payments)
    assert r["cost"]["complete"] is True  # IAM/SG are free configuration resources
    r2 = review("region-not-allowed", payments)  # aws_instance t3.micro is priced
    assert r2["cost"]["complete"] is True
    plan = {"resource_changes": [{"address": "aws_foo.x", "type": "aws_foo", "name": "x",
                                  "change": {"actions": ["create"], "before": None, "after": {}}}]}
    r3 = reviewer.analyze(plan, source="user-supplied-plan", team=payments, committed_usd=0)
    assert "CP-COST-004" in {a["code"] for a in r3["approvals"]} and r3["status"] == "needs_approval"


# --- committed_usd: SQL aggregation ---------------------------------------------------------------------
def _req(db, team, user, app, *, state="Completed", finops="missing", team_id=None):
    from app.models import Request

    r = Request(team_id=team_id or team.id, application_id=app.id, requester_id=user.id, environment="dev",
                region="us-east-1", text="t", state=state, finops=None if finops == "missing" else finops)
    db.add(r)
    db.commit()


@pytest.fixture
def seeded(db, payments):
    from sqlalchemy import select

    from app.models import Application, User

    app_ = db.scalars(select(Application).where(Application.team_id == payments.id)).first()
    user = db.scalars(select(User).where(User.team_id == payments.id)).first()
    return payments, user, app_


def test_committed_usd_is_zero_without_completed_requests(db, seeded):
    from app import pipeline

    team, user, app_ = seeded
    assert pipeline.committed_usd(db, team.id) == 0.0
    _req(db, team, user, app_, state="Awaiting Approval", finops={"monthly_increase_usd": 50.0})
    assert pipeline.committed_usd(db, team.id) == 0.0  # only Completed counts


def test_committed_usd_sums_completed_requests_of_the_team_only(db, seeded):
    from sqlalchemy import select

    from app import pipeline
    from app.models import Team

    team, user, app_ = seeded
    other = db.scalars(select(Team).where(Team.id != team.id)).first()
    _req(db, team, user, app_, finops={"monthly_increase_usd": 10.25})
    assert pipeline.committed_usd(db, team.id) == 10.25
    _req(db, team, user, app_, finops={"monthly_increase_usd": 4.5})
    _req(db, other, user, app_, finops={"monthly_increase_usd": 999.0}, team_id=other.id)  # another team's money
    assert pipeline.committed_usd(db, team.id) == 14.75


def test_committed_usd_ignores_missing_or_null_estimates(db, seeded):
    from app import pipeline

    team, user, app_ = seeded
    _req(db, team, user, app_, finops="missing")  # no finops column at all
    _req(db, team, user, app_, finops={})  # key absent
    _req(db, team, user, app_, finops={"monthly_increase_usd": None})  # unpriced, never counted as 0 spend
    _req(db, team, user, app_, finops={"monthly_increase_usd": 3.0})
    assert pipeline.committed_usd(db, team.id) == 3.0


def test_committed_usd_rounds_to_cents(db, seeded):
    from app import pipeline

    team, user, app_ = seeded
    for v in (0.1, 0.2, 0.004):
        _req(db, team, user, app_, finops={"monthly_increase_usd": v})
    assert pipeline.committed_usd(db, team.id) == 0.3



# --- critical resource types: Python and Rego must agree -------------------------------------------------
def _rego_critical_types() -> set[str]:
    import re

    src = (Path(__file__).parents[2] / "policies/rego/main.rego").read_text()
    body = re.search(r"^critical_types := \{(.*?)\}", src, re.S | re.M).group(1)
    return set(re.findall(r'"([a-z0-9_]+)"', body))


def test_python_and_rego_critical_types_are_identical():
    assert reviewer.CRITICAL_TYPES == _rego_critical_types()  # edit both lists together or this fails


@pytest.mark.parametrize("rtype", sorted(reviewer.CRITICAL_TYPES))
def test_every_critical_type_needs_approval_when_deleted_and_is_flagged_critical(rtype, payments):
    plan = {"format_version": "1.2", "resource_changes": [{
        "address": f"{rtype}.x", "type": rtype, "name": "x",
        "change": {"actions": ["delete"], "before": {"tags": {}}, "after": None}}]}
    r = reviewer.analyze(plan, source="fixture", team=payments, committed_usd=0)
    assert any(c["critical"] for c in r["changes"])  # the Python badge
    assert "CP-DEL-001" in {f["code"] for f in r["approvals"]}  # the Rego rule
