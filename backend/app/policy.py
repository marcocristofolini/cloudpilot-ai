"""Policy engine: runs the Rego policies in policies/rego through `opa eval`.

Fails closed: any engine error raises PolicyEngineError and the caller must not approve.
"""

import copy
import json
import subprocess
from typing import Any

from app.config import get_settings
from app.observability import POLICY_EVALS, tracer

_SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}


class PolicyEngineError(RuntimeError):
    pass


def _norm(f: dict[str, Any], result: str) -> dict[str, Any]:
    return {
        "code": f["code"], "resource": f["resource"], "severity": f["severity"],
        "result": result, "evidence": f.get("evidence", {}), "message": f["msg"],
        "action": f["action"],
    }


def evaluate(plan: dict[str, Any], cost_context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return {"violations": [...blocking], "approvals": [...need a human], "engine": ...}."""
    s = get_settings()
    doc = copy.copy(plan)
    if cost_context is not None:
        doc["cloudpilot_context"] = {"cost": cost_context}
    with tracer.start_as_current_span("policy.evaluate"):
        try:
            proc = subprocess.run(  # noqa: S603
                [s.opa_bin, "eval", "--format", "json", "--stdin-input",
                 "--data", str(s.policies_dir), "data.main"],
                input=json.dumps(doc), capture_output=True, text=True, timeout=15, check=False,
            )
            if proc.returncode != 0:
                raise PolicyEngineError(f"opa exited {proc.returncode}: {proc.stderr[-300:]}")
            value = json.loads(proc.stdout)["result"][0]["expressions"][0]["value"]
        except (OSError, subprocess.TimeoutExpired, KeyError, IndexError, json.JSONDecodeError) as e:
            POLICY_EVALS.labels("error").inc()
            raise PolicyEngineError(f"policy engine unavailable: {e}") from e
    key = lambda f: (_SEVERITY_RANK.get(f["severity"], 9), f["code"], f["resource"])  # noqa: E731
    violations = sorted((_norm(f, "deny") for f in value.get("deny", [])), key=key)
    approvals = sorted((_norm(f, "approval_required") for f in value.get("warn", [])), key=key)
    POLICY_EVALS.labels("blocked" if violations else "approval" if approvals else "clean").inc()
    return {"engine": "opa", "violations": violations, "approvals": approvals}
