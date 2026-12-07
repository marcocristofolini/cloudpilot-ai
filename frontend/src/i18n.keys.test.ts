import { describe, expect, it } from "vitest";
import en from "./i18n/locales/en/translation.json";
import ptBR from "./i18n/locales/pt-BR/translation.json";

// Every non-test source file of the app, as text.
const files = import.meta.glob(["./**/*.{ts,tsx}", "!./**/*.test.{ts,tsx}", "!./i18n/index.ts"], { query: "?raw", import: "default", eager: true }) as Record<string, string>;
const source = Object.values(files).join("\n");

const leaves = (o: unknown, prefix = ""): string[] =>
  typeof o === "object" && o !== null ? Object.entries(o).flatMap(([k, v]) => leaves(v, prefix ? `${prefix}.${k}` : k)) : [prefix];
const base = (k: string) => k.replace(/_(one|other|zero|few|many)$/, ""); // plural variants share one key
const catalogKeys = new Set(leaves(en).map(base));

// Statically referenced keys: t("a.b"), i18n.t("a.b"), i18nKey="a.b"
const staticRefs = [...source.matchAll(/(?:\bt\(\s*|i18nKey=)["']([\w.]+)["']/g)].map((m) => m[1]);
// Dynamic references such as t(`nav.${page}`) or t(`new.${key}`) keep every key under that prefix alive.
const dynamicPrefixes = [...source.matchAll(/\bt\(\s*`([\w.]+\.)\$\{/g)].map((m) => m[1]);

describe("translation keys", () => {
  it("every key used in code exists in the catalogs (no missing translations)", () => {
    const missing = staticRefs.filter((k) => !catalogKeys.has(k));
    expect(missing).toEqual([]);
  });

  it("every catalog key is referenced by code (no unused translations)", () => {
    const unused = [...catalogKeys].filter((k) => !staticRefs.includes(k) && !dynamicPrefixes.some((p) => k.startsWith(p)));
    expect(unused).toEqual([]);
  });

  it("both languages define exactly the same keys", () => {
    expect(leaves(ptBR).sort()).toEqual(leaves(en).sort());
  });
});
