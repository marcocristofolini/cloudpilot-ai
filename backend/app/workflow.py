"""Explicit request state machine. Every transition is persisted and audited."""

from typing import Any, cast

from sqlalchemy import CursorResult, update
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
    prev = req.state  # the caller's snapshot; it may be stale
    # Compare-and-set: the UPDATE only matches while the row is still in the state we validated against.
    # Exactly one of several concurrent callers can win; the others see rowcount 0 and get a 409.
    result = cast(CursorResult[Any], db.execute(
        update(Request).where(Request.id == req.id, Request.state == prev).values(state=to, reason=reason)))
    won = result.rowcount
    if won != 1:
        db.rollback()
        db.refresh(req)
        raise WorkflowError(f"request is no longer {prev} (now {req.state}); reload and retry")
    # History row and audit entry share the transaction with the state change (audit() commits it).
    db.add(Transition(request_id=req.id, from_state=prev, to_state=to, actor=actor,
                      actor_kind=kind, reason=reason, evidence=evidence or {}))
    audit(db, actor=actor, team_id=req.team_id, action="workflow.transition", resource=f"request/{req.id}",
          outcome=to, detail={"from": prev, "reason": reason})
    db.refresh(req)


def check_can_decide(req: Request, user: User) -> None:
    if user.role != "approver":
        raise WorkflowError("only approvers can decide", 403)
    if user.team_id != req.team_id:
        raise WorkflowError("request belongs to another team", 404)
    if user.id == req.requester_id:
        raise WorkflowError("requesters cannot approve their own request", 403)
