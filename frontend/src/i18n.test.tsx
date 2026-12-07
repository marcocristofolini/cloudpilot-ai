import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import i18n, { formatDateTime, formatUsd, STORAGE_KEY } from "./i18n";
import en from "./i18n/locales/en/translation.json";
import ptBR from "./i18n/locales/pt-BR/translation.json";
import NewRequest from "./NewRequest";
import { ReviewResult } from "./ReviewResult";
import type { Me, Review } from "./types";

const json = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
const alice: Me = { username: "alice", role: "developer", team: "payments", auth: "demo" };

const leaves = (o: unknown, prefix = ""): string[] =>
  typeof o === "object" && o !== null ? Object.entries(o).flatMap(([k, v]) => leaves(v, prefix ? `${prefix}.${k}` : k)) : [prefix];

const mockApi = () =>
  vi.fn((url: string) => {
    const t: Record<string, unknown> = {
      "/api/demo/users": [{ username: "alice", display_name: "Alice (developer)", role: "developer" }],
      "/api/me": alice,
      "/api/applications": [{ id: "app1", name: "payments-api" }],
      "/api/requests": [],
    "/api/requests/counts": {},
      "/api/ai/usage": { usage: [], note: "n" },
      "/api/finops/report": { team: "payments", monthly_budget_usd: 1000, committed_usd: 0, remaining_usd: 1000, applications: [], note: "demo" },
    };
    return url in t ? json(t[url]) : json({ detail: "unmocked" }, 404);
  });

let fetchMock: ReturnType<typeof mockApi>;
beforeEach(() => {
  fetchMock = mockApi();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

describe("translation catalogs", () => {
  it("have exactly the same keys in pt-BR and en", () => {
    expect(leaves(ptBR).sort()).toEqual(leaves(en).sort());
  });

  it("have no empty strings and no leftover key names", () => {
    for (const [name, cat] of [["en", en], ["pt-BR", ptBR]] as const) {
      for (const k of leaves(cat)) {
        const v = k.split(".").reduce<unknown>((o, p) => (o as Record<string, unknown>)[p], cat) as string;
        expect(v.trim(), `${name}:${k}`).not.toBe("");
        expect(v, `${name}:${k}`).not.toBe(k);
      }
    }
  });

  it("keeps interpolation placeholders identical between languages", () => {
    const ph = (s: string) => (s.match(/{{\w+}}/g) ?? []).sort().join();
    for (const k of leaves(en)) {
      const get = (c: unknown) => k.split(".").reduce<unknown>((o, p) => (o as Record<string, unknown>)[p], c) as string;
      expect(ph(get(ptBR)), k).toBe(ph(get(en)));
    }
  });

  it("does not translate technical identifiers (policy codes, states in API, module ids)", () => {
    expect(JSON.stringify(ptBR)).not.toMatch(/CP-[A-Z]+-\d+|aws-sqs-queue/);
  });
});

describe("language selection", () => {
  it("renders English and Portuguese from the same app", async () => {
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Overview" })).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Language"), "pt-BR");
    expect(await screen.findByRole("heading", { name: "Visão geral" })).toBeInTheDocument();
    expect(screen.getByRole("complementary")).toHaveTextContent(/não são autenticação de produção/);
    expect(document.documentElement.lang).toBe("pt-BR");
  });

  it("persists the explicit choice and prefers it over the browser language", async () => {
    render(<App />);
    await userEvent.selectOptions(await screen.findByLabelText("Language"), "pt-BR");
    expect(localStorage.getItem(STORAGE_KEY)).toBe("pt-BR");
    // a fresh detection (as on reload) reads the stored value even though navigator.language is English
    const detected = i18n.services.languageDetector.detect();
    expect([detected].flat()[0]).toBe("pt-BR");
  });

  it("maps browser languages: pt-* -> pt-BR, en-* -> en, anything else -> pt-BR", async () => {
    const detect = (nav: string) => {
      vi.spyOn(navigator, "language", "get").mockReturnValue(nav);
      vi.spyOn(navigator, "languages", "get").mockReturnValue([nav]);
      localStorage.clear();
      return [i18n.services.languageDetector.detect()].flat()[0];
    };
    expect(detect("pt-PT")).toBe("pt-BR");
    expect(detect("en-GB")).toBe("en");
    expect(detect("fr-FR")).toBe("pt-BR");
    vi.restoreAllMocks();
  });

  it("keeps the open page and form text when the language changes", async () => {
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "New request" }));
    const box = await screen.findByLabelText("What do you need?");
    await userEvent.type(box, "my half-written request");
    await userEvent.selectOptions(screen.getByLabelText("Language"), "pt-BR");
    expect(await screen.findByLabelText("O que você precisa?")).toHaveValue("my half-written request");
  });
});

describe("pt-BR rendering", () => {
  beforeEach(async () => {
    await i18n.changeLanguage("pt-BR");
  });

  it("validates the form in Portuguese", async () => {
    render(<NewRequest onCreated={vi.fn()} />);
    await userEvent.type(await screen.findByLabelText("O que você precisa?"), "curto");
    await userEvent.click(screen.getByRole("button", { name: "Criar solicitação" }));
    expect(screen.getByText(/pelo menos 10 caracteres/)).toBeInTheDocument();
  });

  it("re-translates an existing validation error when the language changes", async () => {
    await i18n.changeLanguage("en");
    render(<NewRequest onCreated={vi.fn()} />);
    await userEvent.type(await screen.findByLabelText("What do you need?"), "short");
    await userEvent.click(screen.getByRole("button", { name: "Create request" }));
    expect(screen.getByText(/at least 10 characters/)).toBeInTheDocument();
    await i18n.changeLanguage("pt-BR");
    expect(await screen.findByText(/pelo menos 10 caracteres/)).toBeInTheDocument();
  });

  it("explains a network failure in Portuguese", async () => {
    fetchMock.mockImplementation((_url: string, init?: RequestInit) => (init?.method === "POST" ? Promise.reject(new TypeError("down")) : json([{ id: "app1", name: "payments-api" }])));
    render(<NewRequest onCreated={vi.fn()} />);
    await userEvent.type(await screen.findByLabelText("O que você precisa?"), "uma solicitação bem longa");
    await userEvent.click(screen.getByRole("button", { name: "Criar solicitação" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível acessar a API do CloudPilot");
  });

  it("translates review labels, statuses and cost warnings but keeps rule codes and resource names", () => {
    const review = {
      source: "fixture", source_description: "x", status: "blocked", risk: "critical",
      counts: { create: 1, update: 0, delete: 0, replace: 0 },
      changes: [{ address: "aws_s3_bucket.b", type: "aws_s3_bucket", kind: "create", critical: false, iam: false }],
      violations: [{ code: "CP-S3-001", severity: "critical", resource: "aws_s3_bucket.b", message: "m", action: "a", evidence: {} }],
      approvals: [], approvals_required: [],
      cost: { source: "demo-fixture", disclaimer: "d", monthly_increase_usd: 12.5, complete: false, unpriced: ["aws_foo"], items: [{ address: "aws_foo.x", status: "unpriced", before_usd: null, after_usd: null, delta_usd: null, assumption: "" }], recommendations: [] },
      explanation: "e", explained_by: "deterministic-template", unavailable: [],
    } as unknown as Review;
    render(<ReviewResult review={review} />);
    expect(screen.getByText("Bloqueada por política")).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Violações de política (bloqueantes)" })).toBeInTheDocument();
    expect(screen.getByText("CP-S3-001")).toBeInTheDocument();
    expect(screen.getByText(/incompleto: sem preço para aws_foo/)).toBeInTheDocument();
    expect(screen.getByText("sem preço")).toBeInTheDocument();
    expect(screen.getAllByText("n/d").length).toBeGreaterThan(0);
    expect(within(screen.getByRole("table", { name: "Violações de política (bloqueantes)" })).getByText("crítico")).toBeInTheDocument();
  });
});

describe("regional formatting", () => {
  it("formats USD amounts per locale without changing the value or the currency", async () => {
    await i18n.changeLanguage("en");
    expect(formatUsd(1234.5).replace(/\s/g, " ")).toBe("USD 1,234.50");
    await i18n.changeLanguage("pt-BR");
    expect(formatUsd(1234.5).replace(/\s/g, " ")).toBe("USD 1.234,50");
  });

  it("formats dates per locale", async () => {
    await i18n.changeLanguage("en");
    const enText = formatDateTime("2026-03-04T15:30:00Z");
    await i18n.changeLanguage("pt-BR");
    expect(formatDateTime("2026-03-04T15:30:00Z")).not.toBe(enText);
    expect(formatDateTime("2026-03-04T15:30:00Z")).toMatch(/04\/03\/2026/);
  });
});
