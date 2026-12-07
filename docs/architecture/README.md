# Architecture diagrams

Six interactive diagrams generated with [Archify](https://github.com/tt-a1i/archify) from the code in this repository. Editable sources are in `src/*.json`; the `.html` files are the rendered, standalone artifacts (they work offline).

| Diagram | What it shows | Status shown |
|---|---|---|
| [system-architecture.html](system-architecture.html) | Portal, API, PostgreSQL, workflow, AI Gateway, providers, Terraform engine, policy engine, FinOps, MCP, GitHub, observability | **Implemented.** Bedrock and GitHub are tagged *optional, never run against the real service* |
| [infrastructure-request-flow.html](infrastructure-request-flow.html) | Developer → portal/API → AI Gateway → catalog → Terraform → policy → FinOps → approval → PR, with rejection and auto-approval branches | Implemented |
| [ai-gateway.html](ai-gateway.html) | Agent allowlist, input screening, redaction, limits, model routing, provider, error path, accounting and audit | Implemented (local provider; Bedrock path is stub-tested) |
| [terraform-review.html](terraform-review.html) | Plan JSON → parse → policies → cost → risk → status → human approval | Implemented; no live AWS state, no real cloud plans |
| [mcp-architecture.html](mcp-architecture.html) | MCP client, 10 tools, identity, agent allowlist, pipeline, audit | Implemented; stdio only, demo identity |
| [aws-deployment-reference.html](aws-deployment-reference.html) | ECS Fargate, IAM, OIDC, Bedrock, Step Functions, PostgreSQL, S3, OpenTelemetry | **FUTURE REFERENCE. Not built, not provisioned.** Every node is tagged PLANNED |

## Static SVGs
`system-architecture.*.svg` and `infrastructure-request-flow.*.svg` (light and dark) are exported from the HTML for the project READMEs (`node <archify-skill-dir>/bin/export-svg.mjs system-architecture.html system-architecture.light.svg light`, same with `dark`). Re-export them whenever the HTML changes; they are not regenerated automatically.

## Story video and screenshots (`docs/media/`)
`request-flow-story.*.svg` (animated, light/dark) and `request-flow.*.mp4` (1080p, about 80 s, 18 MB each) are generated from `infrastructure-request-flow.html` with Archify's story feature, from a brief with 3 scenes (understand, controls decide, outcome) written in English and Portuguese. Narration changes need a new brief; the diagram labels stay in English. The dashboard screenshots in `docs/media/screenshots/` come from the portal running locally on demo data; re-take them when the UI changes.

## Viewing
Open any `.html` file in a browser (double-click or `file://`). GitHub shows HTML as source, so clone the repo or download the file. Use the toolbar for light/dark, Live/Still motion and export.

## Honesty notes
- The diagrams were derived by reading the modules under `backend/app/`. They were not produced by a static-analysis pass over the whole repository, so relationships are the ones documented in the sources, not an exhaustive dependency graph.
- All six passed Archify's automated gates (schema, delivery, strict check, real-browser check). All six were also inspected visually in a browser. The system diagram was re-laid out by hand (tall FastAPI hub, engines aligned on its right) because the automatic layout produced a tall, tangled result. The AWS reference diagram is readable but its fan-out from ECS is long; it is a future reference, not a runtime diagram.
- The "Conftest" node is CI/local tooling that evaluates the same `policies/rego/main.rego`; it is not part of the runtime API.

## Updating
Edit the matching file in `src/`, then from the repository root (needs Node 20+ and Chrome/Chromium):

```bash
node <archify-skill-dir>/bin/archify.mjs finalize <architecture|workflow> \
  docs/architecture/src/<name>.json docs/architecture/<name>.html --quality showcase --out-dir /tmp/archify-<name>
```
Use `workflow` for `infrastructure-request-flow`, `ai-gateway` and `terraform-review`; `architecture` for the other three. Update the diagrams whenever the module boundaries or flows in `backend/app/` change.
