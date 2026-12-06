# AI governance

All model access goes through `app/ai_gateway.py`. The gateway returns text; it never decides security outcomes.

## Providers
- `local` — deterministic, offline, rule-based (pt-BR/English patterns). Default. Token counts are **estimates** (chars/4) and cost is `0` (no charge).
- `bedrock` — Converse API via the default AWS credential chain (IAM role). Enabled with `BEDROCK_ENABLED=true`. Unit-tested with a stub client only; **not run against real AWS**.

## Controls (each has a test in `backend/tests/test_ai_gateway.py`)
| Control | Behaviour |
|---|---|
| Agent identity | Named agents (`intent-interpreter`, `plan-explainer`, `mcp-readonly`, `mcp-pr-writer`) each list their allowed operations/tools. Nothing is inherited. |
| Model allowlist | `AI_ALLOWED_MODELS`; the fallback chain (`AI_MODEL_CHAIN`) is filtered through it, so a fallback can never use a non-allowlisted model. |
| Input limits | 4000 chars max; per-request token cap per agent. |
| Team limits | Daily token limit per team and per agent; monthly USD budget per team (only priced models contribute — unpriced models record `cost_usd = NULL`, never an invented number). |
| Rate / concurrency | Per team+agent requests/minute (in-memory, single process); bounded concurrent calls; per-call timeout; bounded retries; then fallback. |
| Prompt injection | Trusted instructions and untrusted user text are separate (system vs. `<untrusted_request>` block). Known override patterns are blocked before reaching the model. Model output must match a strict `Intent` schema. Even if a model were fooled, the catalog rejects unknown modules and parameters. |
| Secrets | AWS keys, private keys, GitHub tokens, bearer tokens and `password=`-style values are redacted before the model call and before storage/audit. |
| Audit | Every call (including blocked ones) writes an `ai_usage` row and an audit entry: provider, model, agent, tokens, estimated flag, latency, retries, fallback, outcome. |

Blocked calls return explicit codes: `prompt_injection_suspected`, `prompt_too_large`, `agent_not_authorized`, `request_token_limit`, `team_token_limit`, `agent_token_limit`, `team_budget_exceeded`, `rate_limited`, `concurrency_limit`, `no_allowed_model`, `provider_unavailable`, `invalid_model_output`.

## What the model cannot do
Create modules, alter policies, approve requests, pass free-form commands, or change a review verdict. Explanations from a model are accepted only if every resource type and rule code they mention exists in the analysed evidence; otherwise the deterministic summary is used.

## Limitations
Pattern-based injection screening is a first line, not a guarantee. Rate-limit state is per process. No LiteLLM: a single small gateway is enough until several real providers are needed.
