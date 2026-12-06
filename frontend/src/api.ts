import i18n from "./i18n";
import type { AIUsage, AuditEvent, CatalogModule, DemoUser, FinopsReport, Me, RequestDetail, RequestSummary, Review } from "./types";

let currentUser = localStorage.getItem("cp-user") ?? "alice";

export const getUser = () => currentUser;
export function setUser(username: string) {
  currentUser = username;
  localStorage.setItem("cp-user", username);
}

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

function detailMessage(body: unknown, status: number): string {
  const d = (body as { detail?: unknown })?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((e) => `${(e.loc ?? []).slice(1).join(".")}: ${e.msg}`).join("; ");
  return i18n.t("app.httpFailed", { status });
}

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      ...init,
      headers: { Authorization: `Bearer demo:${currentUser}`, "Content-Type": "application/json" },
    });
  } catch {
    throw new ApiError(i18n.t("app.unreachable"), 0);
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(detailMessage(body, res.status), res.status);
  return body as T;
}

const post = <T>(path: string, data: unknown) => call<T>(path, { method: "POST", body: JSON.stringify(data) });

export const api = {
  users: () => call<DemoUser[]>("/demo/users"),
  me: () => call<Me>("/me"),
  applications: () => call<{ id: string; name: string }[]>("/applications"),
  createRequest: (data: { text: string; application_id: string; environment: string; region: string }) =>
    post<RequestDetail>("/requests", data),
  listRequests: (state?: string) => call<RequestSummary[]>(state ? `/requests?state=${encodeURIComponent(state)}` : "/requests"),
  requestCounts: () => call<Record<string, number>>("/requests/counts"),
  getRequest: (id: string) => call<RequestDetail>(`/requests/${id}`),
  approve: (id: string, comment: string) => post<RequestDetail>(`/requests/${id}/approve`, { comment }),
  reject: (id: string, comment: string) => post<RequestDetail>(`/requests/${id}/reject`, { comment }),
  fixtures: () => call<string[]>("/review/fixtures"),
  review: (body: { fixture: string } | { plan: unknown }) => post<Review>("/review", body),
  finopsReport: () => call<FinopsReport>("/finops/report"),
  catalog: () => call<CatalogModule[]>("/catalog"),
  audit: () => call<AuditEvent[]>("/audit"),
  aiUsage: () => call<AIUsage>("/ai/usage"),
};
