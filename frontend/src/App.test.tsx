import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import i18n from "./i18n";
import NewRequest from "./NewRequest";
import RequestDetail from "./RequestDetail";
import { ReviewResult } from "./ReviewResult";
import type { Me, RequestDetail as Detail, Review } from "./types";

const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));

const cost = {
  source: "demo-fixture",
  disclaimer: "Demonstration estimates. They are not AWS prices.",
  monthly_increase_usd: 1,
  complete: true,
  unpriced: [],
  items: [{ address: "module.q.aws_sqs_queue.this", type: "aws_sqs_queue", actions: ["create"], status: "priced" as const, before_usd: 0, after_usd: 0.4, delta_usd: 0.4, assumption: "assumes 1M requests/month" }],
  recommendations: [],
};

const review = (over: Partial<Review> = {}): Review => ({
  source: "fixture",
  source_description: "x",
  status: "blocked",
  risk: "critical",
  counts: { create: 2, update: 0, delete: 0, replace: 0 },
  changes: [{ address: "module.a.aws_s3_bucket.this", type: "aws_s3_bucket", kind: "create", critical: false, iam: false }],
  violations: [{ code: "CP-S3-001", resource: "module.a.aws_s3_bucket.this", severity: "critical", result: "deny", evidence: { acl: "public-read" }, message: "bucket grants a public ACL", action: "Use a private ACL" }],
  approvals: [],
  approvals_required: [],
  cost,
  explanation: "The plan is BLOCKED by 1 policy violation.",
  explained_by: "deterministic-template",
  unavailable: ["live AWS state was not inspected"],
  ...over,
});

const detail = (over: Partial<Detail> = {}): Detail => ({
  id: "abcdef1234567890",
  state: "Awaiting Approval",
  reason: "human approval required: CP-COST-001",
  text: "I need an SQS queue for payment processing.",
  application: "payments-api",
  environment: "dev",
  region: "us-east-1",
  requester: "alice",
  module_id: "aws-sqs-queue",
  module_version: "1.0.0",
  risk: "medium",
  created_at: "2026-01-01T00:00:00Z",
  monthly_increase_usd: 1,
  params: { name: "payments-api-queue", message_retention_days: 14 },
  files: { "infra/terraform/stacks/payments-api/q/main.tf": 'module "q" {}' },
  validation: { status: "skipped", reason: "not enabled" },
  review: review({ status: "needs_approval", risk: "medium", violations: [], approvals_required: [{ kind: "finance", reason: "relevant cost increase" }] }),
  finops: cost,
  pr: null,
  transitions: [{ from: "Draft", to: "Validating", actor: "alice", actor_kind: "human", reason: "submitted", at: "2026-01-01T00:00:00Z" }],
  ...over,
});

const me = (username: string, role: Me["role"]): Me => ({ username, role, team: "payments", auth: "demo identity — not production authentication" });

let fetchMock: ReturnType<typeof vi.fn>;
beforeEach(() => {
  fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

describe("NewRequest", () => {
  it("validates the form before calling the API", async () => {
    fetchMock.mockImplementation(() => json([{ id: "app1", name: "payments-api" }]));
    render(<NewRequest onCreated={vi.fn()} />);
    await screen.findByLabelText("What do you need?");
    await userEvent.type(screen.getByLabelText("What do you need?"), "short");
    await userEvent.click(screen.getByRole("button", { name: "Create request" }));
    expect(screen.getByText(/at least 10 characters/)).toBeInTheDocument();
    expect(screen.getByLabelText("What do you need?")).toHaveAttribute("aria-invalid", "true");
    expect(fetchMock).toHaveBeenCalledTimes(1); // only the applications lookup
  });

  it("submits the request with the selected options and reports the new id", async () => {
    const onCreated = vi.fn();
    fetchMock.mockImplementation((_url: string, init?: RequestInit) =>
      init?.method === "POST" ? json(detail({ id: "newid", state: "Completed" }), 201) : json([{ id: "app1", name: "payments-api" }]),
    );
    render(<NewRequest onCreated={onCreated} />);
    await screen.findByLabelText("What do you need?");
    await userEvent.click(screen.getByRole("button", { name: /Use the example request/ }));
    await userEvent.selectOptions(screen.getByLabelText("Environment"), "staging");
    await userEvent.click(screen.getByRole("button", { name: "Create request" }));
    await waitFor(() => expect(onCreated).toHaveBeenCalledWith("newid"));
    const post = fetchMock.mock.calls.find(([, i]) => i?.method === "POST")!;
    expect(JSON.parse(post[1].body)).toEqual({ text: i18n.t("new.example"), application_id: "app1", environment: "staging", region: "us-east-1" });
    expect(post[1].headers.Authorization).toMatch(/^Bearer demo:/);
  });

  it("shows API errors as an alert", async () => {
    fetchMock.mockImplementation((_url: string, init?: RequestInit) =>
      init?.method === "POST" ? json({ detail: "application not found" }, 404) : json([{ id: "app1", name: "payments-api" }]),
    );
    render(<NewRequest onCreated={vi.fn()} />);
    await screen.findByLabelText("What do you need?");
    await userEvent.type(screen.getByLabelText("What do you need?"), "a perfectly long request");
    await userEvent.click(screen.getByRole("button", { name: "Create request" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("application not found");
  });

  it("explains a network failure", async () => {
    fetchMock.mockImplementation((_url: string, init?: RequestInit) =>
      init?.method === "POST" ? Promise.reject(new TypeError("down")) : json([{ id: "app1", name: "payments-api" }]),
    );
    render(<NewRequest onCreated={vi.fn()} />);
    await screen.findByLabelText("What do you need?");
    await userEvent.type(screen.getByLabelText("What do you need?"), "a perfectly long request");
    await userEvent.click(screen.getByRole("button", { name: "Create request" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Cannot reach the CloudPilot API");
  });
});

describe("ReviewResult", () => {
  it("labels the source and shows violations with severity and evidence", () => {
    render(<ReviewResult review={review()} />);
    expect(screen.getByTestId("source-label")).toHaveTextContent("hand-written plan, not a real terraform plan");
    expect(screen.getByText("Blocked by policy")).toBeInTheDocument();
    const table = screen.getByRole("table", { name: "Policy violations (blocking)" });
    expect(within(table).getByText("CP-S3-001")).toBeInTheDocument();
    expect(within(table).getByText("critical")).toBeInTheDocument();
    expect(screen.getByText(/live AWS state was not inspected/)).toBeInTheDocument();
  });

  it("flags incomplete cost instead of showing zero", () => {
    const c = { ...cost, complete: false, unpriced: ["aws_foo"], items: [{ ...cost.items[0], status: "unpriced" as const, delta_usd: null, before_usd: null, after_usd: null }] };
    render(<ReviewResult review={review({ cost: c, violations: [], status: "needs_approval" })} />);
    expect(screen.getByText(/incomplete: no price for aws_foo/)).toBeInTheDocument();
    expect(screen.getByText("unpriced")).toBeInTheDocument();
    expect(screen.getAllByText("n/a").length).toBeGreaterThan(0);
  });
});

describe("RequestDetail", () => {
  const open = async (d: Detail, user: Me) => {
    fetchMock.mockImplementation(() => json(d));
    render(<RequestDetail id={d.id} me={user} />);
    await screen.findByRole("heading", { name: /Request abcdef12/ });
  };

  it("shows the interpretation, parameters and the Terraform", async () => {
    await open(detail(), me("alice", "developer"));
    expect(screen.getByText("aws-sqs-queue")).toBeInTheDocument();
    expect(screen.getByText("message_retention_days")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Terraform" }));
    expect(screen.getByText(/module "q" \{\}/)).toBeInTheDocument();
  });

  it("does not let the requester approve their own request", async () => {
    await open(detail(), me("alice", "developer"));
    await userEvent.click(screen.getByRole("tab", { name: "Approval" }));
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    expect(screen.getByText(/Only approvers of the requesting team/)).toBeInTheDocument();
  });

  it("does not let an approver approve their own request", async () => {
    await open(detail({ requester: "bob" }), me("bob", "approver"));
    await userEvent.click(screen.getByRole("tab", { name: "Approval" }));
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    expect(screen.getByText("You cannot approve your own request.")).toBeInTheDocument();
  });

  it("lets another approver approve and reloads the state", async () => {
    let calls = 0;
    fetchMock.mockImplementation((_url: string, init?: RequestInit) => {
      if (init?.method === "POST") return json(detail({ state: "Completed" }));
      calls += 1;
      return json(calls === 1 ? detail() : detail({ state: "Completed", reason: "done", pr: { status: "unavailable", reason: "GitHub App credentials are not configured" } }));
    });
    render(<RequestDetail id="abcdef1234567890" me={me("bob", "approver")} />);
    await screen.findByRole("heading", { name: /Request abcdef12/ });
    await userEvent.click(screen.getByRole("tab", { name: "Approval" }));
    await userEvent.type(screen.getByLabelText("Comment"), "looks fine");
    await userEvent.click(screen.getByRole("button", { name: "Approve" }));
    const post = fetchMock.mock.calls.find(([, i]) => i?.method === "POST")!;
    expect(post[0]).toBe("/api/requests/abcdef1234567890/approve");
    expect(JSON.parse(post[1].body)).toEqual({ comment: "looks fine" });
    await waitFor(() => expect(screen.getAllByText("Completed").length).toBeGreaterThan(0));
    await userEvent.click(screen.getByRole("tab", { name: "Overview" }));
    expect(screen.getByText(/Nothing was provisioned/)).toBeInTheDocument();
    expect(screen.getByText(/Pull request unavailable: GitHub App credentials are not configured/)).toBeInTheDocument();
  });

  it("shows a rejection with its reason and the history", async () => {
    await open(detail({ state: "Rejected", reason: "AI gateway: prompt_injection_suspected: input looks like an attempt to override instructions", module_id: null, files: null, review: null, finops: null }), me("alice", "developer"));
    expect(screen.getByText(/Rejected: AI gateway: prompt_injection_suspected/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "History" }));
    expect(screen.getByText(/Draft → Validating/)).toBeInTheDocument();
  });

  it("shows an error when the request cannot be loaded", async () => {
    fetchMock.mockImplementation(() => json({ detail: "request not found" }, 404));
    render(<RequestDetail id="nope" me={me("alice", "developer")} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("request not found");
  });
});

const apiMock = (user: Me = me("alice", "developer"), extra: Record<string, unknown> = {}) => (url: string) => {
  const table: Record<string, unknown> = {
    "/api/demo/users": [{ username: "alice", display_name: "Alice (developer)", role: "developer" }, { username: "bob", display_name: "Bob (approver)", role: "approver" }],
    "/api/me": user,
    "/api/applications": [{ id: "app1", name: "payments-api" }],
    "/api/requests": [],
    "/api/requests/counts": {},
    "/api/ai/usage": { usage: [], note: "n" },
    "/api/finops/report": { team: "payments", monthly_budget_usd: 1000, committed_usd: 0, remaining_usd: 1000, applications: [], note: "demo" },
    ...extra,
  };
  return url in table ? json(table[url]) : json({ detail: `unmocked ${url}` }, 404);
};

describe("App", () => {
  it("shows the demo disclaimers, opens on the overview and switches identity", async () => {
    fetchMock.mockImplementation(apiMock());
    render(<App />);
    expect(screen.getByRole("complementary")).toHaveTextContent(/not production authentication/);
    expect(screen.getByRole("complementary")).toHaveTextContent(/not AWS prices/);
    await screen.findByRole("heading", { name: "Overview" });
    expect(screen.getByRole("button", { name: "Overview" })).toHaveAttribute("aria-current", "page");
    await userEvent.selectOptions(screen.getByLabelText("Demo user"), "bob");
    expect(localStorage.getItem("cp-user")).toBe("bob");
  });

  it("navigates to the new request form", async () => {
    fetchMock.mockImplementation(apiMock());
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "New request" }));
    await screen.findByRole("form", { name: "New infrastructure request" });
  });

  it("overview shows real counts and the approver prompt", async () => {
    const row = (state: Detail["state"], id: string) => ({ ...detail({ state, id }), transitions: undefined });
    fetchMock.mockImplementation(apiMock(me("bob", "approver"), { "/api/requests": [row("Awaiting Approval", "a1"), row("Rejected", "r1"), row("Completed", "c1")], "/api/requests/counts": { "Awaiting Approval": 1, Rejected: 1, Completed: 1 } }));
    render(<App />);
    expect(await screen.findByText("1 request waiting for your decision")).toBeInTheDocument();
    const awaiting = screen.getByText("Awaiting approval").closest("div")!;
    expect(within(awaiting).getByText("1")).toBeInTheDocument();
  });

  it("approvals page lists only requests awaiting approval", async () => {
    const row = (state: Detail["state"], id: string, text: string) => ({ ...detail({ state, id, text }), transitions: undefined });
    fetchMock.mockImplementation(apiMock(me("bob", "approver"), { "/api/requests?state=Awaiting%20Approval": [row("Awaiting Approval", "a1x", "needs a decision")] }));
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Approvals" }));
    expect(await screen.findByText("needs a decision")).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([u]) => String(u).includes("state=Awaiting%20Approval"))).toBe(true);
  });
});
