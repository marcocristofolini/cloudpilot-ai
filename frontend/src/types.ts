export type State = "Draft" | "Validating" | "Rejected" | "Awaiting Approval" | "Approved" | "Completed";

export interface Finding {
  code: string;
  resource: string;
  severity: "critical" | "high" | "medium" | "low";
  result: "deny" | "approval_required";
  evidence: Record<string, unknown>;
  message: string;
  action: string;
}

export interface CostItem {
  address: string;
  type: string;
  actions: string[];
  status: "priced" | "unpriced";
  before_usd: number | null;
  after_usd: number | null;
  delta_usd: number | null;
  assumption: string;
}

export interface Cost {
  source: string;
  disclaimer: string;
  monthly_increase_usd: number;
  complete: boolean;
  unpriced: string[];
  items: CostItem[];
  recommendations: { resource: string; recommendation: string; justification: string }[];
}

export interface Review {
  source: "fixture" | "user-supplied-plan" | "synthetic-from-catalog";
  source_description: string;
  status: "blocked" | "needs_approval" | "auto_approved";
  risk: "low" | "medium" | "high" | "critical";
  counts: { create: number; update: number; delete: number; replace: number };
  changes: { address: string; type: string; kind: string; critical: boolean; iam: boolean }[];
  violations: Finding[];
  approvals: Finding[];
  approvals_required: { kind: string; reason: string }[];
  cost: Cost;
  explanation: string;
  explained_by: string;
  unavailable: string[];
}

export interface Transition {
  from: State;
  to: State;
  actor: string;
  actor_kind: string;
  reason: string;
  at: string;
}

export interface RequestSummary {
  id: string;
  state: State;
  reason: string | null;
  text: string;
  application: string;
  environment: string;
  region: string;
  requester: string;
  module_id: string | null;
  module_version: string | null;
  risk: Review["risk"] | null;
  created_at: string;
  monthly_increase_usd: number | null;
}

export interface RequestDetail extends RequestSummary {
  params: Record<string, unknown> | null;
  files: Record<string, string> | null;
  validation: { status: string; reason?: string } | null;
  review: Review | null;
  finops: Cost | null;
  pr: { status: string; url?: string; reason?: string } | null;
  transitions: Transition[];
}

export interface Me {
  username: string;
  role: "developer" | "approver";
  team: string;
  auth: string;
}

export interface DemoUser {
  username: string;
  display_name: string;
  role: string;
}

export interface FinopsReport {
  team: string;
  monthly_budget_usd: number;
  committed_usd: number;
  remaining_usd: number;
  applications: { application: string; requests: number; monthly_increase_usd: number }[];
  note: string;
}

export interface CatalogModule {
  id: string;
  name: string;
  version: string;
  description: string;
  resource_type: string;
  criticality: string;
  allowed_regions: string[];
  required_tags: string[];
  security_rules: string[];
}

export interface AuditEvent {
  at: string;
  actor: string;
  action: string;
  resource: string;
  outcome: string;
  correlation_id: string | null;
}

export interface AIUsage {
  usage: { agent: string; outcome: string; calls: number; tokens: number }[];
  note: string;
}
