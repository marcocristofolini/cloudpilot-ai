from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import catalog, pipeline, reviewer, workflow
from app.audit import audit
from app.auth import current_user, team_of
from app.config import get_settings
from app.db import get_db
from app.models import AIUsage, Application, AuditLog, Request, Transition, User
from app.policy import PolicyEngineError

router = APIRouter(prefix="/api")


class NewRequest(BaseModel):
    text: str = Field(min_length=10, max_length=4000)
    application_id: str
    environment: Literal["dev", "staging", "prod"] = "dev"
    region: Literal["us-east-1", "us-west-2", "sa-east-1"] = "us-east-1"


class Decision(BaseModel):
    comment: str = Field(default="", max_length=500)


class ReviewBody(BaseModel):
    fixture: str | None = None
    plan: dict[str, Any] | None = None

    @model_validator(mode="after")
    def one_of(self) -> "ReviewBody":
        if (self.fixture is None) == (self.plan is None):
            raise ValueError("provide exactly one of fixture or plan")
        return self


def serialize(db: Session, r: Request, detail: bool = True) -> dict[str, Any]:
    app = db.get(Application, r.application_id)
    out: dict[str, Any] = {
        "id": r.id, "state": r.state, "reason": r.reason, "text": r.text,
        "application": app.name if app else None, "environment": r.environment, "region": r.region,
        "requester": db.get(User, r.requester_id).username,  # type: ignore[union-attr]
        "module_id": r.module_id, "module_version": r.module_version,
        "risk": (r.review or {}).get("risk"), "created_at": r.created_at, "updated_at": r.updated_at,
        "monthly_increase_usd": (r.finops or {}).get("monthly_increase_usd"),
    }
    if detail:
        out.update(params=r.params, files=r.files, validation=r.validation, review=r.review,
                   finops=r.finops, pr=r.pr, transitions=[
                       {"from": t.from_state, "to": t.to_state, "actor": t.actor, "actor_kind": t.actor_kind,
                        "reason": t.reason, "evidence": t.evidence, "at": t.at}
                       for t in db.scalars(select(Transition).where(Transition.request_id == r.id).order_by(Transition.id))])
    return out


def own_request(db: Session, user: User, request_id: str) -> Request:
    r = db.get(Request, request_id)
    if r is None or r.team_id != user.team_id:  # same answer for missing and foreign: no existence leak
        raise HTTPException(404, "request not found")
    return r


@router.get("/demo/users")
def demo_users(db: Session = Depends(get_db)) -> list[dict[str, str]]:
    """Lists demo identities so the UI can switch between them. Demo mode only."""
    if get_settings().auth_mode != "demo":
        raise HTTPException(404, "not found")
    return [{"username": u.username, "display_name": u.display_name, "role": u.role}
            for u in db.scalars(select(User).order_by(User.username))]


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    t = team_of(db, user)
    return {"username": user.username, "role": user.role, "team": t.name, "team_id": t.id,
            "limits": {"monthly_budget_usd": t.monthly_budget_usd, "request_cost_limit_usd": t.request_cost_limit_usd,
                       "increase_approval_threshold_usd": t.increase_approval_threshold_usd},
            "auth": "demo identity — not production authentication"}


@router.get("/applications")
def applications(user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict[str, str]]:
    return [{"id": a.id, "name": a.name} for a in db.scalars(select(Application).where(Application.team_id == user.team_id))]


@router.get("/catalog")
def get_catalog(_: User = Depends(current_user)) -> list[dict[str, Any]]:
    return [m.describe() for m in catalog.CATALOG.values()]


@router.post("/requests", status_code=201)
def create_request(body: NewRequest, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    app = db.get(Application, body.application_id)
    if app is None or app.team_id != user.team_id:
        raise HTTPException(404, "application not found")
    req = pipeline.submit(db, user, team_of(db, user), app, text=body.text, environment=body.environment, region=body.region)
    return serialize(db, req)


@router.get("/requests")
def list_requests(state: str | None = None, user: User = Depends(current_user),
                  db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    """Newest 100 of the team's requests; `state` filters first so old pending requests are never cut off."""
    q = select(Request).where(Request.team_id == user.team_id)
    if state:
        q = q.where(Request.state == state)
    return [serialize(db, r, detail=False) for r in db.scalars(q.order_by(Request.created_at.desc()).limit(100))]


@router.get("/requests/counts")
def request_counts(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict[str, int]:
    """Exact per-state totals for the team (not limited to the newest 100)."""
    rows = db.execute(select(Request.state, func.count()).where(Request.team_id == user.team_id).group_by(Request.state))
    return {s: n for s, n in rows}


@router.get("/requests/{request_id}")
def get_request(request_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return serialize(db, own_request(db, user, request_id))


def _decide(request_id: str, body: Decision, approve: bool, user: User, db: Session) -> dict[str, Any]:
    req = own_request(db, user, request_id)
    try:
        return serialize(db, pipeline.decide(db, req, user, approve=approve, comment=body.comment))
    except workflow.WorkflowError as e:
        audit(db, actor=user.username, team_id=user.team_id, action="approval.denied", resource=f"request/{req.id}",
              outcome="denied", detail={"reason": str(e)})  # outcome is varchar(64); the message can be longer
        raise HTTPException(e.status, str(e)) from e


@router.post("/requests/{request_id}/approve")
def approve(request_id: str, body: Decision, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return _decide(request_id, body, True, user, db)


@router.post("/requests/{request_id}/reject")
def reject(request_id: str, body: Decision, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return _decide(request_id, body, False, user, db)


@router.get("/review/fixtures")
def fixtures(_: User = Depends(current_user)) -> list[str]:
    return pipeline.list_fixtures()


@router.post("/review")
def review(body: ReviewBody, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    team = team_of(db, user)
    try:
        plan = pipeline.load_fixture(body.fixture) if body.fixture else reviewer.load_json_plan(body.plan)  # type: ignore[arg-type]
        res = reviewer.analyze(plan, source="fixture" if body.fixture else "user-supplied-plan", team=team,
                               committed_usd=pipeline.committed_usd(db, team.id), explain=pipeline.explainer(db, user.username, team))
    except reviewer.PlanError as e:
        raise HTTPException(422, str(e)) from e
    except PolicyEngineError as e:
        raise HTTPException(503, str(e)) from e
    audit(db, actor=user.username, team_id=team.id, action="review.analyze", resource=body.fixture or "uploaded-plan",
          outcome=res["status"])
    return res


@router.get("/finops/report")
def finops_report(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    t = team_of(db, user)
    done = db.scalars(select(Request).where(Request.team_id == t.id, Request.state == "Completed")).all()
    by_app: dict[str, dict[str, Any]] = {}
    for r in done:
        name = db.get(Application, r.application_id).name  # type: ignore[union-attr]
        e = by_app.setdefault(name, {"application": name, "requests": 0, "monthly_increase_usd": 0.0})
        e["requests"] += 1
        e["monthly_increase_usd"] = round(e["monthly_increase_usd"] + ((r.finops or {}).get("monthly_increase_usd") or 0.0), 2)
    committed = pipeline.committed_usd(db, t.id)
    return {"team": t.name, "monthly_budget_usd": t.monthly_budget_usd, "committed_usd": committed,
            "remaining_usd": round(t.monthly_budget_usd - committed, 2), "applications": list(by_app.values()),
            "source": "demo-fixture", "note": "Sums of demonstration estimates for Completed requests; no AWS billing data."}


@router.get("/audit")
def audit_log(user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.scalars(select(AuditLog).where(AuditLog.team_id == user.team_id).order_by(AuditLog.id.desc()).limit(100))
    return [{"at": a.at, "actor": a.actor, "action": a.action, "resource": a.resource, "outcome": a.outcome,
             "correlation_id": a.correlation_id} for a in rows]


@router.get("/ai/usage")
def ai_usage(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.execute(select(AIUsage.agent, AIUsage.outcome, func.count(), func.sum(AIUsage.input_tokens + AIUsage.output_tokens))
                      .where(AIUsage.team_id == user.team_id).group_by(AIUsage.agent, AIUsage.outcome)).all()
    return {"usage": [{"agent": a, "outcome": o, "calls": n, "tokens": int(t or 0)} for a, o, n, t in rows],
            "note": "Local-provider token counts are estimates (chars/4); local cost is 0 by definition."}
