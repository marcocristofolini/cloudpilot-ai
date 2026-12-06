# MCP server

Official Python SDK (`mcp` 2.x, `MCPServer`), **stdio** transport. Start: `cd backend && uv run python -m app.mcp_server`.

Identity comes from the launching environment (a remote, authenticated transport is planned):

| Variable | Default | Meaning |
|---|---|---|
| `CLOUDPILOT_MCP_USER` | `alice` | demo user whose team scopes all data |
| `CLOUDPILOT_MCP_AGENT` | `mcp-readonly` | agent profile; decides which tools are reachable |

Example client entry:
```json
{"mcpServers": {"cloudpilot": {"command": "uv", "args": ["run", "--directory", "backend", "python", "-m", "app.mcp_server"],
  "env": {"DATABASE_URL": "postgresql+psycopg://...", "CLOUDPILOT_MCP_USER": "alice", "CLOUDPILOT_MCP_AGENT": "mcp-readonly"}}}}
```

## Tools
`get_service_catalog`, `get_terraform_modules`, `validate_terraform`, `generate_terraform_preview`, `estimate_infrastructure_cost`,
`analyze_iam_policy`, `evaluate_security_policies`, `get_deployment_status`, `get_cloud_compliance_status`, `create_pull_request`.

- `mcp-readonly` can call the nine read tools. `mcp-pr-writer` can call only `get_deployment_status` and `create_pull_request`. Read agents cannot write.
- Inputs are typed (JSON Schema from the signatures) and validated against the catalog; **no free-form HCL, shell, filesystem or AWS access**, and no arbitrary Terraform commands.
- Each call is authorized per tool, time-limited (30 s), audited (allowed and denied) and counted in `cp_mcp_calls_total`.
- Expected rejections return their message; unexpected crashes return a generic error (SDK behaviour) so internals do not leak.
- `get_deployment_status` and `get_cloud_compliance_status` report **unavailable** — there is no provisioning or AWS inventory integration. They never invent state.
- `create_pull_request` needs a `Completed` request of the caller's team, an allowlisted repo and configured GitHub App credentials; otherwise it returns `unavailable`.
