"""MCP server (stdio). Every tool call is authorized per tool, time-limited, audited and metered.

Identity comes from the process environment (CLOUDPILOT_MCP_USER / CLOUDPILOT_MCP_AGENT), set by
whoever launches the server. The agent decides which tools are reachable (least privilege):
`mcp-readonly` cannot create pull requests. A remote, authenticated transport is a planned phase.
"""

import json
import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from typing import Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import catalog, github, pipeline, policy, reviewer
from app.ai_gateway import AGENTS
from app.audit import audit
from app.db import SessionLocal
from app.models import Application, Request, Team, User
from app.observability import MCP_CALLS, tracer

TOOL_TIMEOUT_S = 30
MAX_POLICY_CHARS = 20_000
Env = Literal["dev", "staging", "prod"]
Region = Literal["us-east-1", "us-west-2", "sa-east-1"]
_pool = ThreadPoolExecutor(max_workers=4)


def build_server(username: str, agent_name: str) -> MCPServer:
    server = MCPServer("cloudpilot")
    agent = AGENTS.get(agent_name)

    def run(tool: str, fn: Callable[[Session, User, Team], dict[str, Any]], detail: dict[str, Any] | None = None) -> dict[str, Any]:
        def guarded() -> dict[str, Any]:
            with SessionLocal() as db:
                user = db.scalar(select(User).where(User.username == username))
                if user is None or agent is None:
                    MCP_CALLS.labels(tool, "denied").inc()
                    raise ToolError("unknown identity")
                team = db.get(Team, user.team_id)
                if tool not in agent.tools:
                    audit(db, actor=username, team_id=team.id, action=f"mcp.{tool}", resource=agent_name,  # type: ignore[union-attr]
                          outcome="denied", detail=detail)
                    MCP_CALLS.labels(tool, "denied").inc()
                    raise ToolError(f"agent {agent_name!r} is not authorized to call {tool}")
                try:
                    with tracer.start_as_current_span(f"mcp.{tool}"):
                        result = fn(db, user, team)  # type: ignore[arg-type]
                except (catalog.CatalogError, reviewer.PlanError, PermissionError, ValueError) as e:
                    audit(db, actor=username, team_id=team.id, action=f"mcp.{tool}", resource=agent_name,  # type: ignore[union-attr]
                          outcome="rejected", detail={**(detail or {}), "error": str(e)})
                    MCP_CALLS.labels(tool, "rejected").inc()
                    raise ToolError(str(e)) from e  # expected rejections are shown to the client; crashes stay generic
                audit(db, actor=username, team_id=team.id, action=f"mcp.{tool}", resource=agent_name,  # type: ignore[union-attr]
                      outcome="ok", detail=detail)
                MCP_CALLS.labels(tool, "ok").inc()
                return result

        try:
            return _pool.submit(guarded).result(timeout=TOOL_TIMEOUT_S)
        except FutureTimeout as e:
            MCP_CALLS.labels(tool, "timeout").inc()
            raise TimeoutError(f"{tool} exceeded {TOOL_TIMEOUT_S}s") from e

    def app_name(db: Session, user: User, name: str) -> str:
        a = db.scalar(select(Application).where(Application.name == name, Application.team_id == user.team_id))
        if a is None:
            raise PermissionError("application not found in your team")
        return a.name

    def prev(db: Session, user: User, team: Team, module_id: str, params: dict[str, Any], application: str,
             environment: str, region: str) -> dict[str, Any]:
        return pipeline.preview(db, user=user.username, team=team, application=app_name(db, user, application),
                                environment=environment, region=region, module_id=module_id, params=params)

    @server.tool()
    def get_service_catalog() -> dict[str, Any]:
        """List approved infrastructure modules and the applications of the caller's team."""
        return run("get_service_catalog", lambda db, u, t: {
            "modules": [{k: m.describe()[k] for k in ("id", "name", "version", "description", "criticality")}
                        for m in catalog.CATALOG.values()],
            "applications": [a.name for a in db.scalars(select(Application).where(Application.team_id == u.team_id))]})

    @server.tool()
    def get_terraform_modules(module_id: str | None = None) -> dict[str, Any]:
        """Describe approved Terraform modules: typed parameters, defaults, constraints, security rules."""
        def fn(db: Session, u: User, t: Team) -> dict[str, Any]:
            mods = [catalog.get_module(module_id)] if module_id else list(catalog.CATALOG.values())
            return {"modules": [m.describe() for m in mods]}
        return run("get_terraform_modules", fn, {"module_id": module_id})

    @server.tool()
    def validate_terraform(module_id: str, params: dict[str, Any], application: str, environment: Env = "dev",
                           region: Region = "us-east-1") -> dict[str, Any]:
        """Validate parameters against the approved module and the generated Terraform. No free-form HCL."""
        def fn(db: Session, u: User, t: Team) -> dict[str, Any]:
            o = prev(db, u, t, module_id, params, application, environment, region)
            return {"params": o["params"], "validation": o["validation"], "files": sorted(o["files"])}
        return run("validate_terraform", fn, {"module_id": module_id})

    @server.tool()
    def generate_terraform_preview(module_id: str, params: dict[str, Any], application: str, environment: Env = "dev",
                                   region: Region = "us-east-1") -> dict[str, Any]:
        """Render the Terraform files for an approved module. Nothing is written or applied."""
        def fn(db: Session, u: User, t: Team) -> dict[str, Any]:
            o = prev(db, u, t, module_id, params, application, environment, region)
            return {"module": f"{o['spec'].id}@{o['spec'].version}", "params": o["params"], "files": o["files"]}
        return run("generate_terraform_preview", fn, {"module_id": module_id})

    @server.tool()
    def estimate_infrastructure_cost(module_id: str, params: dict[str, Any], application: str, environment: Env = "dev",
                                     region: Region = "us-east-1") -> dict[str, Any]:
        """Demonstration cost estimate (not AWS pricing) for an approved module configuration."""
        def fn(db: Session, u: User, t: Team) -> dict[str, Any]:
            cost: dict[str, Any] = prev(db, u, t, module_id, params, application, environment, region)["review"]["cost"]
            return cost
        return run("estimate_infrastructure_cost", fn, {"module_id": module_id})

    @server.tool()
    def analyze_iam_policy(policy_json: str) -> dict[str, Any]:
        """Run the deterministic IAM policies (wildcards) over an IAM policy document."""
        def fn(db: Session, u: User, t: Team) -> dict[str, Any]:
            if len(policy_json) > MAX_POLICY_CHARS:
                raise ValueError("policy document too large")
            try:
                json.loads(policy_json)
            except json.JSONDecodeError as e:
                raise ValueError(f"policy_json is not valid JSON: {e}") from e
            plan = {"resource_changes": [{"address": "aws_iam_policy.submitted", "type": "aws_iam_policy", "name": "submitted",
                                          "change": {"actions": ["create"], "before": None, "after": {"policy": policy_json}}}]}
            return policy.evaluate(plan)
        return run("analyze_iam_policy", fn, {"chars": len(policy_json)})

    @server.tool()
    def evaluate_security_policies(fixture: str | None = None, module_id: str | None = None, params: dict[str, Any] | None = None,
                                   application: str | None = None, environment: Env = "dev",
                                   region: Region = "us-east-1") -> dict[str, Any]:
        """Evaluate policies on a named local plan fixture, or on an approved module configuration."""
        def fn(db: Session, u: User, t: Team) -> dict[str, Any]:
            if fixture:
                return reviewer.analyze(pipeline.load_fixture(fixture), source="fixture", team=t,
                                        committed_usd=pipeline.committed_usd(db, t.id))
            if not (module_id and application):
                raise ValueError("provide fixture, or module_id + params + application")
            review: dict[str, Any] = prev(db, u, t, module_id, params or {}, application, environment, region)["review"]
            return review
        return run("evaluate_security_policies", fn, {"fixture": fixture, "module_id": module_id})

    @server.tool()
    def get_deployment_status(request_id: str) -> dict[str, Any]:
        """Workflow state of a request. Deployment itself is unavailable: nothing is provisioned."""
        def fn(db: Session, u: User, t: Team) -> dict[str, Any]:
            r = db.get(Request, request_id)
            if r is None or r.team_id != u.team_id:
                raise PermissionError("request not found")
            return {"request_id": r.id, "state": r.state, "reason": r.reason, "pr": r.pr,
                    "deployment": {"status": "unavailable",
                                   "reason": "no provisioning integration exists; Completed means preparation finished"}}
        return run("get_deployment_status", fn, {"request_id": request_id})

    @server.tool()
    def get_cloud_compliance_status() -> dict[str, Any]:
        """Cloud compliance posture. Unavailable: there is no AWS inventory integration."""
        return run("get_cloud_compliance_status", lambda db, u, t: {
            "available": False, "reason": "no AWS inventory/Config integration; no compliance data is reported"})

    @server.tool()
    def create_pull_request(request_id: str) -> dict[str, Any]:
        """Open a PR (never merged) for a Completed request, only in allowlisted repos on cloudpilot/* branches."""
        def fn(db: Session, u: User, t: Team) -> dict[str, Any]:
            r = db.get(Request, request_id)
            if r is None or r.team_id != u.team_id:
                raise PermissionError("request not found")
            if r.state != "Completed" or not r.files:
                raise ValueError("only Completed requests with generated files can open a pull request")
            if r.pr and r.pr.get("status") == "created":
                return dict(r.pr)
            pr = pipeline.open_pr(db, r, actor=u.username)
            r.pr = pr
            db.commit()
            return pr
        return run("create_pull_request", fn, {"request_id": request_id, "configured": github.configured()})

    return server


def main() -> None:
    build_server(os.getenv("CLOUDPILOT_MCP_USER", "alice"), os.getenv("CLOUDPILOT_MCP_AGENT", "mcp-readonly")).run(transport="stdio")


if __name__ == "__main__":
    main()
