"""Terraform PR Reviewer: deterministic analysis of a `terraform show -json` plan."""

import json
import logging
import re
from collections.abc import Callable
from typing import Any

from app import finops, policy

log = logging.getLogger(__name__)

SOURCES = {
    "fixture": "Local fixture (hand-written plan in examples/terraform-plans)",
    "user-supplied-plan": "Plan JSON supplied by the caller; provenance not verified",
    "synthetic-from-catalog": "Preview mirrored from the approved module; not a real terraform plan",
}
CRITICAL_TYPES = {"aws_db_instance", "aws_rds_cluster", "aws_dynamodb_table", "aws_kms_key", "aws_iam_role"}


class PlanError(ValueError):
    pass


def classify(actions: list[str]) -> str:
    if "delete" in actions and "create" in actions:
        return "replace"
    for a in ("create", "update", "delete"):
        if a in actions:
            return a
    return "none"


def summarize(plan: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(plan.get("resource_changes"), list):
        raise PlanError("plan JSON has no resource_changes list (expected `terraform show -json`)")
    changes = []
    for rc in plan["resource_changes"]:
        try:
            kind = classify(rc["change"]["actions"])
            changes.append({"address": rc["address"], "type": rc["type"], "kind": kind,
                            "critical": rc["type"] in CRITICAL_TYPES,
                            "iam": rc["type"].startswith("aws_iam_")})
        except (KeyError, TypeError) as e:
            raise PlanError(f"malformed resource_changes entry: {e}") from e
    counts = {k: sum(c["kind"] == k for c in changes) for k in ("create", "update", "delete", "replace")}
    return {"counts": counts, "changes": [c for c in changes if c["kind"] != "none"]}


def risk_level(findings: list[dict[str, Any]], summary: dict[str, Any]) -> str:
    sev = {f["severity"] for f in findings}
    if "critical" in sev:
        return "critical"
    if "high" in sev:
        return "high"
    c = summary["counts"]
    if "medium" in sev or c["delete"] or c["replace"] or c["update"]:
        return "medium"
    return "low"


def template_explanation(evidence: dict[str, Any]) -> str:
    """Deterministic natural-language summary built only from analysed evidence."""
    c = evidence["counts"]
    parts = [f"{n} {k}" for k, n in c.items() if n]
    types = sorted({ch["type"] for ch in evidence["changes"]})
    text = (f"The plan would apply {', '.join(parts) or 'no'} resource change(s)"
            + (f" affecting {', '.join(types)}." if types else "."))
    v, a = evidence["violations"], evidence["approvals"]
    if v:
        text += f" It is BLOCKED by {len(v)} policy violation(s): " + "; ".join(
            f"{f['code']} on {f['resource']}" for f in v) + "."
    elif a:
        text += f" It needs approval ({len(a)} finding(s)): " + "; ".join(
            f"{f['code']} on {f['resource']}" for f in a) + "."
    else:
        text += " No policy violations were found and no approval is required."
    cost = evidence["cost"]
    if cost["complete"]:
        text += (f" Estimated monthly cost change: US$ {cost['monthly_increase_usd']:.2f}"
                 " (demonstration estimate, not AWS pricing).")
    else:
        text += f" The cost estimate is incomplete: no price data for {', '.join(cost['unpriced'])}."
    return text


def grounded(text: str, evidence: dict[str, Any]) -> bool:
    """Reject explanations that mention resource types or rule codes absent from the evidence."""
    known_types = {c["type"] for c in evidence["changes"]} | {
        f["resource"].split(".")[-2] for f in evidence["violations"] + evidence["approvals"]
        if f["resource"].count(".") >= 1}
    known_codes = {f["code"] for f in evidence["violations"] + evidence["approvals"]}
    if not all(t in known_types for t in re.findall(r"\baws_[a-z0-9_]+", text)):
        return False
    return all(c in known_codes for c in re.findall(r"\bCP-[A-Z0-9]+-\d{3}\b", text))


def analyze(
    plan: dict[str, Any],
    *,
    source: str,
    team: Any,
    committed_usd: float,
    explain: Callable[[dict[str, Any]], str] | None = None,
) -> dict[str, Any]:
    summary = summarize(plan)
    est = finops.estimate(plan)
    ctx = finops.cost_context(team, committed_usd, est)
    pol = policy.evaluate(plan, ctx)
    findings = pol["violations"] + pol["approvals"]
    status = "blocked" if pol["violations"] else "needs_approval" if pol["approvals"] else "auto_approved"
    approvals_required = []
    if any(f["code"] == "CP-COST-001" for f in pol["approvals"]):
        approvals_required.append({"kind": "finance", "reason": "relevant cost increase"})
    if any(f["code"] != "CP-COST-001" for f in pol["approvals"]):
        approvals_required.append({"kind": "human", "reason": "destructive, critical or production change"})
    evidence = {**summary, "status": status, **pol,
                "cost": {k: est[k] for k in ("monthly_increase_usd", "complete", "unpriced")}}
    template = template_explanation(evidence)
    explanation, explained_by = template, "deterministic-template"
    if explain:
        try:
            candidate = explain(evidence)
            if grounded(candidate, evidence):
                explanation, explained_by = candidate, "ai-gateway"
        except Exception as e:  # noqa: BLE001 - explanation is optional; the verdict never depends on it
            log.warning("explanation unavailable, using template: %s", e)
    unavailable = ["live AWS state was not inspected (no AWS integration in this build)"]
    if not est["complete"]:
        unavailable.append(f"cost data missing for: {', '.join(est['unpriced'])}")
    return {
        "source": source, "source_description": SOURCES[source], "status": status,
        "risk": risk_level(findings, summary), **summary, **pol,
        "approvals_required": approvals_required, "cost": est, "explanation": explanation,
        "explained_by": explained_by, "recommendations": est["recommendations"],
        "unavailable": unavailable,
    }


def load_json_plan(raw: str | dict[str, Any]) -> dict[str, Any]:
    try:
        plan = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError as e:
        raise PlanError(f"invalid JSON: {e}") from e
    if not isinstance(plan, dict):
        raise PlanError("plan must be a JSON object")
    return plan
