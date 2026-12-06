# CloudPilot AI — Product

## Product
CloudPilot AI is an Internal Developer Platform (portfolio-grade). Developers request approved infrastructure in plain
language (pt-BR or English); the platform turns it into an allowlisted Terraform module, checks it against policy and
demo cost guardrails, and routes it to a human approver when needed. It never runs `terraform apply`.

## Platform
web

## Users
- **Developers** (confirmed): request infrastructure, read the review, see why something was blocked or needs approval.
- **Approvers / platform engineers** (confirmed): same team, not the requester; decide on flagged requests.
- Same dashboard, role-aware. Portfolio reviewers are a secondary audience (inferred, not a design driver).

## Product Purpose
Make secure infrastructure the easy path: the LLM only interprets; the catalog, Rego policies and a human decide.

## Positioning
Engineering tool for control and clarity, not a marketing site. Honesty is a feature: demo data and unbuilt
integrations are always labelled.

## Operating Context
Mode: **Operate** (task completion, scanability, consistency). Local demo stack; auth is demo-only
(`Bearer demo:<user>`). Prices are `demo-fixture`. Bedrock and GitHub App paths are not exercised against real services.

## Brand Personality (from the brief)
Engineering, security, control, reliability, operational clarity, technical maturity. Avoid a generic SaaS-template look.

## Strategic Principles
1. Show state and reasons before decoration: every status has a visible why.
2. Never present demo or incomplete data as real; label it where it appears.
3. Only show metrics the API actually provides.
4. Security decisions are never styled as model output.

## Accessibility & Inclusion
Keyboard navigable, visible focus, accessible labels and error states, sufficient contrast; bilingual (pt-BR default, en).

## Provenance
The user confirmed the primary users in this session. Everything else is inferred from the master prompt and the
repository; there was no other interview round.
