"""Explicit request state machine. Every transition is persisted and audited."""

from typing import Any

from sqlalchemy.orm import Session

from app.audit import audit
from app.models import Request, Transition, User

ALLOWED: dict[str, set[str]] = {
    "Draft": {"Validating", "Rejected"},
    "Validating": {"Rejected", "Awaiting Approval", "Approved"},
    "Awaiting Approval": {"Approved", "Rejected"},
    "Approved": {"Completed"},
    "Rejected": set(),
    "Completed": set(),
}


class WorkflowError(Exception):
    def __init__(self, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.status = status


def transition(db: Session, req: Request, to: str, *, actor: str, kind: str, reason: str,
               evidence: dict[str, Any] | None = None) -> None:
    """kind: human | policy-engine | agent. Only humans (or the policy engine on a clean
    review) can move a request to Approved; an agent never can."""
    if to not in ALLOWED.get(req.state, set()):
        raise WorkflowError(f"invalid transition {req.state} -> {to}")
    if to == "Approved":
        clean = (req.review or {}).get("status") == "auto_approved"
        if kind == "agent" or kind not in {"human", "policy-engine"}:
            raise WorkflowError("agents cannot approve requests", 403)
        if kind == "policy-engine" and not clean:
            raise WorkflowError("only a clean policy review may be auto-approved", 403)
        if kind == "human" and req.state != "Awaiting Approval":
            raise WorkflowError("a human approval needs the request to be Awaiting Approval")
    prev = req.state
    # State, history row and audit entry are committed together (audit() commits), so the row lock
    # taken by the caller is held until the new state is visible and history can never disagree with it.
    req.state, req.reason = to, reason
    db.add(Transition(request_id=req.id, from_state=prev, to_state=to, actor=actor,
                      actor_kind=kind, reason=reason, evidence=evidence or {}))
    audit(db, actor=actor, team_id=req.team_id, action="workflow.transition", resource=f"request/{req.id}",
          outcome=to, detail={"from": prev, "reason": reason})


def check_can_decide(req: Request, user: User) -> None:
    if user.role != "approver":
        raise WorkflowError("only approvers can decide", 403)
    if user.team_id != req.team_id:
        raise WorkflowError("request belongs to another team", 404)
    if user.id == req.requester_id:
        raise WorkflowError("requesters cannot approve their own request", 403)
