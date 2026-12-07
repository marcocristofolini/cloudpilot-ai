"""Request orchestration: interpret -> catalog -> render -> validate -> policies -> FinOps -> state."""

import json
import logging
from collections.abc import Callable
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import catalog, github, reviewer, terraform, workflow
from app.ai_gateway import GatewayError, get_gateway
from app.audit import audit
from app.config import get_settings
from app.models import Application, Request, Team, User
from app.observability import APPROVALS, COST_ESTIMATE, tracer
from app.policy import PolicyEngineError
from app.safety import redact

log = logging.getLogger(__name__)


def committed_usd(db: Session, team_id: str) -> float:
    """Monthly run-rate already committed by Completed requests of the team (demo estimates).

    Summed in SQL (JSON key -> float). Requests with no estimate, or a null one, add nothing.
    shortcut: not atomic with later approvals; concurrent submissions can both fit the same remaining budget
    (see docs/finops.md). A hard cap needs an atomic reservation, which the MVP does not have."""
    total = db.scalar(select(func.coalesce(func.sum(Request.finops["monthly_increase_usd"].as_float()), 0.0))
                      .where(Request.team_id == team_id, Request.state == "Completed"))
    return round(total or 0.0, 2)


def list_fixtures() -> list[str]:
    return sorted(p.stem for p in get_settings().fixtures_dir.glob("*.json"))


def load_fixture(name: str) -> dict[str, Any]:
    if name not in list_fixtures():  # name must match a real file: no path traversal
        raise reviewer.PlanError(f"unknown fixture {name!r}")
    plan: dict[str, Any] = json.loads((get_settings().fixtures_dir / f"{name}.json").read_text())
    return plan


def explainer(db: Session, user: str, team: Team) -> Callable[[dict[str, Any]], str]:
    return lambda evidence: get_gateway().explain(db, user=user, team=team, evidence=evidence)


def preview(db: Session, *, user: str, team: Team, application: str, environment: str, region: str,
            module_id: str | None, params: dict[str, Any]) -> dict[str, Any]:
    """Everything derived from an approved module + validated params. Raises CatalogError."""
    spec = catalog.get_module(module_id)
    if environment not in catalog.ENVIRONMENTS or region not in spec.allowed_regions:
        raise catalog.CatalogError(f"environment/region not approved for {spec.id}")
    p = catalog.validate_params(spec, params)
    ctx = catalog.Context(team=team.name, application=application, environment=environment,
                          region=region, cost_center=team.cost_center)
    files = terraform.render(spec, p, ctx)
    validation = terraform.validate(files, spec)
    plan = catalog.planned_plan(spec, p, ctx)
    review = reviewer.analyze(plan, source="synthetic-from-catalog", team=team,
                              committed_usd=committed_usd(db, team.id), explain=explainer(db, user, team))
    return {"spec": spec, "params": p.model_dump(), "files": files, "validation": validation,
            "plan": plan, "review": review}


def submit(db: Session, user: User, team: Team, app: Application, *, text: str, environment: str,
           region: str) -> Request:
    clean, secrets = redact(text)
    req = Request(team_id=team.id, application_id=app.id, requester_id=user.id, environment=environment,
                  region=region, text=clean, state="Draft")
    db.add(req)
    db.commit()
    audit(db, actor=user.username, team_id=team.id, action="request.create", resource=f"request/{req.id}",
          outcome="created", detail={"secrets_redacted": secrets})

    def reject(reason: str, evidence: dict[str, Any] | None = None) -> Request:
        workflow.transition(db, req, "Rejected", actor="policy-engine", kind="policy-engine",
                            reason=reason, evidence=evidence)
        return req

    workflow.transition(db, req, "Validating", actor=user.username, kind="human", reason="submitted for validation")
    with tracer.start_as_current_span("request.process"):
        try:
            intent = get_gateway().interpret(db, user=user.username, team=team, text=clean)
            if intent.module_id is None:
                return reject("no approved catalog module matches this request")
            spec = catalog.get_module(intent.module_id)
            params = dict(intent.params)
            params.setdefault("name", f"{app.name}-{'queue' if spec.resource_type == 'aws_sqs_queue' else 'bucket'}")
            out = preview(db, user=user.username, team=team, application=app.name, environment=environment,
                          region=region, module_id=intent.module_id, params=params)
        except GatewayError as e:
            return reject(f"AI gateway: {e.code}: {e}", {"gateway_code": e.code})
        except catalog.CatalogError as e:
            return reject(str(e), {"catalog": "rejected"})
        except PolicyEngineError as e:
            return reject(f"policy engine unavailable, failing closed: {e}")
        except reviewer.PlanError as e:
            return reject(str(e))
        except Exception:
            request_id = req.id
            log.exception("unexpected error while processing request %s", request_id)
            db.rollback()  # discard the half-finished transaction
            db.refresh(req)  # if the database is down this raises: we must not claim a rejection we could not persist
            if req.state == "Validating":
                return reject("internal error while validating")  # generic: no exception text reaches the user
            return req
    review = out["review"]
    req.module_id, req.module_version = out["spec"].id, out["spec"].version
    req.params, req.files, req.plan = out["params"], out["files"], out["plan"]
    req.validation, req.review, req.finops = out["validation"], review, review["cost"]
    COST_ESTIMATE.observe(max(0.0, review["cost"]["monthly_increase_usd"]))
    db.commit()
    evidence = {"status": review["status"], "risk": review["risk"],
                "codes": [f["code"] for f in review["violations"] + review["approvals"]]}
    if out["validation"]["status"] == "failed":
        return reject("generated Terraform failed validation", {"validation": out["validation"]})
    if review["status"] == "blocked":
        return reject("blocked by policy: " + ", ".join(sorted(set(evidence["codes"]))), evidence)
    if review["status"] == "needs_approval":
        workflow.transition(db, req, "Awaiting Approval", actor="policy-engine", kind="policy-engine",
                            reason="human approval required: " + ", ".join(sorted(set(evidence["codes"]))), evidence=evidence)
        return req
    workflow.transition(db, req, "Approved", actor="policy-engine", kind="policy-engine",
                        reason="clean review, low criticality: automatic validation", evidence=evidence)
    return finalize(db, req)


def finalize(db: Session, req: Request) -> Request:
    """Approved -> Completed. Completed means preparation/validation finished; nothing is provisioned."""
    req.pr = open_pr(db, req, actor="cloudpilot")
    workflow.transition(db, req, "Completed", actor="cloudpilot", kind="policy-engine",
                        reason="preparation and validation finished; no infrastructure was provisioned",
                        evidence={"pr": req.pr["status"]})
    return req


def open_pr(db: Session, req: Request, *, actor: str) -> dict[str, Any]:
    s = get_settings()
    repo = s.github_allowed_repos[0] if s.github_allowed_repos else ""
    try:
        res = github.create_pull_request(
            repo=repo, branch=f"{github.BRANCH_PREFIX}{req.id[:8]}-{req.module_id}", files=req.files or {},
            title=f"CloudPilot: {req.module_id} (request {req.id[:8]})",
            body=github.build_pr_body(req))
    except github.GitHubError as e:
        res = {"status": "failed", "reason": str(e)}
    except Exception:
        # Never strand an Approved request: the only way out of Approved is Completed.
        log.exception("unexpected error while opening the PR for request %s", req.id)
        res = {"status": "failed", "reason": "internal error while opening the pull request"}
    audit(db, actor=actor, team_id=req.team_id, action="pr.create", resource=f"request/{req.id}", outcome=res["status"])
    return res


def decide(db: Session, req: Request, user: User, *, approve: bool, comment: str) -> Request:
    workflow.check_can_decide(req, user)
    if approve:
        workflow.transition(db, req, "Approved", actor=user.username, kind="human", reason=comment or "approved")
        APPROVALS.labels("approved").inc()
        return finalize(db, req)
    workflow.transition(db, req, "Rejected", actor=user.username, kind="human", reason=comment or "rejected")
    APPROVALS.labels("rejected").inc()
    return req
