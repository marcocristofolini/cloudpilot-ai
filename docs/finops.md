# FinOps

**All prices in this build are demonstration values from a built-in table. They are not AWS prices.** Every API response and UI view carries
`source: "demo-fixture"` and a disclaimer. Use Infracost or the AWS Pricing API for real numbers (planned).

## What exists
- Per-resource monthly estimate with the assumption stated (for example "assumes 1M requests/month"); before/after deltas for updates, replacements and deletions.
- **Missing data is never zero.** A resource type without a price is `unpriced`, the estimate is marked `complete: false`, and rule `CP-COST-004` requires human review.
  Configuration-only resources (bucket policy, IAM policy…) are explicitly priced at 0 with the reason "no direct charge".
- Attribution through the mandatory tags (`team`, `application`, `cost_center`).
- Guardrails per team (seeded demo values): request limit (`CP-COST-002`, blocks), budget remaining (`CP-COST-003`, blocks), approval threshold (`CP-COST-001`, extra approval).
  Budget "committed" = sum of estimated increases of the team's `Completed` requests.
- Recommendations with justification (for example an oversized non-production RDS class).
- Report per application: `GET /api/finops/report`.
- Infracost is only *detected* (`infracost` on PATH); its output is not ingested yet.

## Budget accounting and its concurrency limit

- "Committed" spend is the SQL sum (`SUM(finops.monthly_increase_usd)`) over the team's `Completed` requests.
  Requests without an estimate, or with an unpriced one, add nothing; they are never counted as 0 USD of known spend.
- This is **not a hard cap**. The check reads the sum and the request is committed later, so two requests
  submitted at the same moment can both see the same remaining budget and together exceed it. A hard limit
  needs an atomic reservation (or a per-team lock around check + commit), which the MVP does not implement.
- Estimates are demo values (`demo-fixture`), not billing data.

## Not built
Idle-resource and drift detection (need AWS inventory/billing data), real price lookup, cost history beyond completed requests.
