import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import i18n from "./i18n";
import NewRequest from "./NewRequest";
import RequestDetail from "./RequestDetail";
import { ReviewResult } from "./ReviewResult";
import type { Me, RequestDetail as Detail, Review } from "./types";

// Automated WCAG 2.x A/AA scan in jsdom. jsdom has no layout engine, so colour contrast is NOT checked here
// (it was checked in a real browser, see docs/accessibility.md). This test guards structure, names and landmarks.
async function violations(container: Element = document.body) {
  const r = await axe.run(container, {
    runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] },
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } }, // `region` needs a full page; App test below enables it
  });
  return r.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
}

const json = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
const bob: Me = { username: "bob", role: "approver", team: "payments", team_id: "t", auth: "demo", limits: {} } as unknown as Me;
const cost = { source: "demo-fixture", disclaimer: "demo", monthly_increase_usd: 1, complete: false, unpriced: ["aws_x"], recommendations: [{ resource: "r", recommendation: "do", justification: "why" }],
  items: [{ address: "a.b", type: "t", actions: ["create"], status: "unpriced", before_usd: null, after_usd: null, delta_usd: null, assumption: "none" }] };
const review = {
  source: "fixture", source_description: "x", status: "needs_approval", risk: "high", counts: { create: 1, update: 0, delete: 1, replace: 0 },
  changes: [{ address: "a.b", type: "aws_db_instance", kind: "delete", critical: true, iam: true }],
  violations: [{ code: "CP-S3-001", resource: "a.b", severity: "critical", result: "deny", evidence: { a: 1 }, message: "m", action: "act" }],
  approvals: [{ code: "CP-DEL-001", resource: "a.b", severity: "high", result: "warn", evidence: {}, message: "m", action: "act" }],
  approvals_required: [{ kind: "platform", reason: "r" }], cost, explanation: "e", explained_by: "deterministic-template", unavailable: ["x"],
} as unknown as Review;
const detail = { id: "abcdef1234567890", state: "Awaiting Approval", reason: "r", text: "need a queue", requester: "alice", application: "payments-api", environment: "dev", region: "us-east-1",
  module_id: "aws-sqs-queue", module_version: "1.0.0", params: { a: 1 }, files: { "main.tf": "x" }, review, finops: cost, validation: { status: "skipped", reason: "off" },
  risk: "high", pr: null, transitions: [{ from: "Draft", to: "Validating", actor: "alice", actor_kind: "human", reason: "r", at: "2026-01-01T00:00:00Z" }] } as unknown as Detail;
const apps = [{ id: "app1", name: "payments-api" }];
const rows = [{ id: "abcdef1234567890", state: "Awaiting Approval", text: "need a queue", application: "payments-api", module_id: "aws-sqs-queue", risk: "high", monthly_increase_usd: 1, requester: "alice" }];

beforeEach(() => {
  const table: Record<string, unknown> = {
    "/api/demo/users": [{ username: "bob", display_name: "Bob (approver)", role: "approver" }], "/api/me": bob, "/api/applications": apps,
    "/api/requests": rows, "/api/requests/counts": { "Awaiting Approval": 1 }, "/api/ai/usage": { usage: [{ agent: "a", outcome: "ok", calls: 2, tokens: 10 }], note: "n" },
    "/api/finops/report": { team: "payments", monthly_budget_usd: 1000, committed_usd: 1, remaining_usd: 999, applications: [{ application: "x", requests: 1, monthly_increase_usd: 1 }], note: "demo" },
    "/api/catalog": [{ id: "aws-sqs-queue", name: "SQS", version: "1", description: "d", resource_type: "aws_sqs_queue", criticality: "low", allowed_regions: ["us-east-1"], required_tags: ["team"], security_rules: ["r"] }],
    "/api/audit": [{ at: "2026-01-01T00:00:00Z", actor: "bob", action: "x", resource: "request/1", outcome: "ok", correlation_id: null }],
    "/api/requests/abcdef1234567890": detail, "/api/review/fixtures": ["f1"],
  };
  vi.stubGlobal("fetch", vi.fn((url: string) => (url in table ? json(table[url]) : json({ detail: "nf" }, 404))));
});
afterEach(() => vi.unstubAllGlobals());

describe.each(["en", "pt-BR"])("axe (%s)", (lang) => {
  beforeEach(() => i18n.changeLanguage(lang));

  it("every page of the app has no violations, including landmarks", async () => {
    const { container } = render(<App />);
    const names = lang === "en"
      ? ["Overview", "New request", "Requests", "Approvals", "Catalog", "Plan reviewer", "FinOps", "AI Gateway", "Audit trail"]
      : ["Visão geral", "Nova solicitação", "Solicitações", "Aprovações", "Catálogo", "Revisor de plano", "FinOps", "AI Gateway", "Trilha de auditoria"];
    for (const n of names) {
      await userEvent.click(await screen.findByRole("button", { name: n, exact: true } as never));
      await screen.findAllByRole("heading", { level: 1 });
      const r = await axe.run(container, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "best-practice"] }, rules: { "color-contrast": { enabled: false } } });
      expect(r.violations.map((v) => `${n}: ${v.id}`), n).toEqual([]);
    }
  });

  it("the form with validation errors is accessible", async () => {
    const { container } = render(<NewRequest onCreated={vi.fn()} />);
    await userEvent.click(await screen.findByRole("button", { name: i18n.t("new.submit") }));
    expect(await screen.findByText(i18n.t("new.errShort"))).toBeInTheDocument();
    expect(await violations(container)).toEqual([]);
  });

  it("every request detail tab, including the approver panel, is accessible", async () => {
    const { container } = render(<RequestDetail id="abcdef1234567890" me={bob} />);
    for (const tab of await screen.findAllByRole("tab")) {
      await userEvent.click(tab);
      expect(await violations(container), tab.textContent ?? "").toEqual([]);
    }
  });

  it("the review result with findings and cost is accessible", async () => {
    const { container } = render(<ReviewResult review={review} />);
    expect(await violations(container)).toEqual([]);
  });
});

describe("keyboard", () => {
  it("moves focus to the main content when the view changes (not on first load)", async () => {
    await i18n.changeLanguage("en");
    render(<App />);
    await screen.findByRole("heading", { level: 1, name: "Overview" });
    expect(document.activeElement?.id).not.toBe("main");
    await userEvent.click(screen.getByRole("button", { name: "Catalog" }));
    await screen.findByRole("heading", { level: 1, name: "Service catalog" });
    expect(document.activeElement?.id).toBe("main");
  });

  it("tabs are reachable and operable with the keyboard, and the scrollable tables are focusable", async () => {
    await i18n.changeLanguage("en");
    render(<RequestDetail id="abcdef1234567890" me={bob} />);
    const tabs = await screen.findAllByRole("tab");
    tabs[0].focus();
    await userEvent.keyboard("{Enter}");
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");
    for (const region of screen.getAllByRole("region")) expect(region).toHaveAttribute("tabindex", "0");
  });
});
