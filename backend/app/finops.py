"""FinOps engine. Prices below are DEMO values for illustration, never AWS list prices.

Missing price data is reported as unpriced, never as zero. Infracost is detected but its output
is not ingested yet (planned phase).
"""

import shutil
from typing import Any

PRICING_SOURCE = "demo-fixture"
PRICING_DISCLAIMER = (
    "Demonstration estimates from a built-in table with stated assumptions. "
    "They are not AWS prices; use Infracost or the AWS Pricing API for real numbers."
)

_DB = {"db.t3.micro": 15, "db.t3.small": 30, "db.t3.medium": 60, "db.t3.large": 120,
       "db.m5.large": 140, "db.r5.large": 175, "db.r5.xlarge": 350, "db.r5.2xlarge": 700}
_EC2 = {"t3.micro": 8, "t3.small": 16, "t3.medium": 30, "t3.large": 60, "m5.large": 70,
        "m5.xlarge": 140}
_FIXED = {
    "aws_sqs_queue": (0.40, "assumes 1M requests/month"),
    "aws_s3_bucket": (2.30, "assumes 100 GB stored"),
    "aws_cloudwatch_metric_alarm": (0.10, "one standard-resolution alarm"),
    "aws_nat_gateway": (33.0, "one gateway running 730 h, excludes data processing"),
}
# Configuration-only resources with no direct charge.
_FREE = {
    "aws_s3_bucket_versioning", "aws_s3_bucket_public_access_block", "aws_s3_bucket_policy",
    "aws_s3_bucket_server_side_encryption_configuration", "aws_s3_bucket_ownership_controls",
    "aws_s3_bucket_lifecycle_configuration", "aws_s3_bucket_acl",
    "aws_sqs_queue_redrive_allow_policy", "aws_iam_policy", "aws_iam_role",
    "aws_iam_role_policy", "aws_security_group", "aws_vpc_security_group_ingress_rule",
}


def infracost_status() -> dict[str, Any]:
    found = shutil.which("infracost") is not None
    return {"available": found, "used": False,
            "note": "Infracost detection only; ingestion is a planned phase."}


def price(rtype: str, attrs: dict[str, Any] | None) -> tuple[float | None, str]:
    """Monthly USD for one resource state, or None when no price data exists."""
    a = attrs or {}
    if rtype in _FREE:
        return 0.0, "no direct charge (configuration resource)"
    if rtype == "aws_db_instance":
        base = _DB.get(a.get("instance_class", ""))
        if base is None:
            return None, f"no demo price for instance_class {a.get('instance_class')!r}"
        storage = float(a.get("allocated_storage") or 0) * 0.115
        return round(base + storage, 2), f"{a.get('instance_class')} + {a.get('allocated_storage', 0)} GB gp storage"
    if rtype == "aws_instance":
        base = _EC2.get(a.get("instance_type", ""))
        if base is None:
            return None, f"no demo price for instance_type {a.get('instance_type')!r}"
        return float(base), f"{a['instance_type']} on-demand 730 h"
    if rtype in _FIXED:
        usd, why = _FIXED[rtype]
        return usd, why
    return None, "no demo price for this resource type"


def estimate(plan: dict[str, Any]) -> dict[str, Any]:
    items, unpriced = [], []
    increase = after_total = 0.0
    tags: dict[str, str] = {}
    for rc in plan.get("resource_changes", []):
        actions = rc["change"]["actions"]
        if actions in (["no-op"], ["read"]):
            continue
        before, after = rc["change"].get("before"), rc["change"].get("after")
        b_usd, _ = price(rc["type"], before) if before is not None else (0.0, "")
        a_usd, why = price(rc["type"], after) if after is not None else (0.0, "")
        item: dict[str, Any] = {"address": rc["address"], "type": rc["type"], "actions": actions,
                                "assumption": why}
        if b_usd is None or a_usd is None:
            item.update(status="unpriced", before_usd=None, after_usd=None, delta_usd=None)
            unpriced.append(rc["type"])
        else:
            item.update(status="priced", before_usd=b_usd, after_usd=a_usd,
                        delta_usd=round(a_usd - b_usd, 2))
            increase += a_usd - b_usd
            after_total += a_usd
        items.append(item)
        tags = tags or {k: v for k, v in ((after or before or {}).get("tags") or {}).items()
                        if k in ("team", "application", "environment", "cost_center")}
    return {
        "source": PRICING_SOURCE, "disclaimer": PRICING_DISCLAIMER, "currency": "USD",
        "period": "month", "items": items, "monthly_increase_usd": round(increase, 2),
        "monthly_after_usd": round(after_total, 2), "complete": not unpriced,
        "unpriced": sorted(set(unpriced)), "attribution": tags,
        "recommendations": recommend(plan), "infracost": infracost_status(),
    }


def recommend(plan: dict[str, Any]) -> list[dict[str, str]]:
    out = []
    for rc in plan.get("resource_changes", []):
        after = rc["change"].get("after") or {}
        env = (after.get("tags") or {}).get("environment", "")
        if rc["type"] == "aws_db_instance" and env != "prod":
            if after.get("instance_class", "") in ("db.r5.xlarge", "db.r5.2xlarge", "db.m5.large"):
                out.append({"resource": rc["address"], "recommendation": "Use a smaller class",
                            "justification": f"{after['instance_class']} in a non-production "
                            f"environment ({env or 'untagged'}); db.t3.medium is usually enough "
                            "unless sustained load requires otherwise."})
        if rc["type"] == "aws_instance" and after.get("instance_type", "") in ("m5.xlarge",) and env != "prod":
            out.append({"resource": rc["address"], "recommendation": "Use a smaller instance",
                        "justification": "m5.xlarge in a non-production environment may be oversized."})
        if rc["type"] == "aws_db_instance" and rc["change"]["actions"] == ["update"]:
            before = rc["change"].get("before") or {}
            if before.get("instance_class") != after.get("instance_class"):
                out.append({"resource": rc["address"], "recommendation": "Validate the resize",
                            "justification": f"instance_class changes from {before.get('instance_class')} "
                            f"to {after.get('instance_class')}; confirm utilization data supports it."})
    return out


def cost_context(team: Any, committed_usd: float, est: dict[str, Any]) -> dict[str, Any]:
    """Limits handed to the Rego cost rules. `committed_usd` = increases already approved."""
    return {
        "complete": est["complete"], "unpriced": est["unpriced"],
        "monthly_increase_usd": est["monthly_increase_usd"],
        "request_limit_usd": team.request_cost_limit_usd,
        "approval_threshold_usd": team.increase_approval_threshold_usd,
        "budget_remaining_usd": round(team.monthly_budget_usd - committed_usd, 2),
    }
