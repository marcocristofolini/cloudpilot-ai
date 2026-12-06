# CloudPilot AI — Design system

Mode: **Operate** (a task UI for developers and approvers). Scanability and consistency outrank expression; the brand lives in restraint, status clarity and honest labelling. Product context: `PRODUCT.md`. Implementation: `frontend/src/styles.css` (tokens) and `frontend/src/ui.tsx` (shared components).

## Principles
1. **Honest by default.** Demo identity and demo prices are announced in a persistent banner and per-figure hints. Missing data renders `n/a` / "unpriced", never `0`.
2. **Real numbers only.** The Overview shows counts computed from API responses. No decorative charts or invented KPIs.
3. **One accent.** Blue is for actions and links; green/amber/red are reserved for status. Colour is never the only signal: badges always carry text.
4. **Dense but legible.** Tables over cards for lists; cards only for grouping a page.

## Tokens (`:root` in styles.css)
| Role | Token | Value |
|---|---|---|
| Page / surface / border | `--bg` `--card` `--line` | #f4f6f9 / #fff / #d9dfe7 |
| Text / muted | `--fg` `--muted` | #14202e / #4d5b6b |
| Accent | `--brand` | #0b5cad (links, primary button, active tab) |
| Success / warning / danger | `--ok` `--warn` `--danger` + `-bg` tints | status text on its tint, chosen for ≥ 4.5:1 (not independently measured) |
| Sidebar | `--side-bg` `--side-fg` | #101a28 / #dbe4f0 |
| Focus | outline | 3px #ffb000, 2px offset, on every `:focus-visible` |
| Spacing | `--s1…--s6` | 4px scale (.25–2rem) |
| Type | system UI stack; mono for ids, codes and Terraform | base 15px/1.5, h2 1.35rem |

## Layout and navigation
- Desktop: fixed 15rem sidebar (Work: Overview, New request, Requests, Approvals · Governance: Catalog, Plan reviewer, FinOps, AI Gateway, Audit trail) + content column (max 72rem).
- ≤ 60rem: sidebar becomes a top bar and nav wraps. ≤ 40rem: fields stack, stat tiles shrink. Tables scroll horizontally inside `.table-wrap`.
- The sidebar footer holds the demo-user switch and the language switch. A skip link targets `#main`.

## Components (shared, in `ui.tsx` unless noted)
`PageHeader`, `Stat` (label/value/hint, warn/bad tone), `Badge` (text from `enum.*`, colour from kind), `Usd` (locale-formatted USD, `n/a` for null), `EmptyState`, `ErrorAlert` (`role="alert"`), `Loading` (`role="status"`), `Tabs`, and `RequestTable` (shared by Overview, Requests, Approvals).
Forms use visible `<label>`s, with `aria-invalid` + `aria-describedby` for errors. Errors are stored as keys so they re-translate on a language switch.
Not built (YAGNI): modal dialogs, skeleton loaders, charts, a Team Settings page. Approvals use inline controls; loading is a polite status line. MCP tools are documented in `docs/mcp.md`, not shown in the UI.

## Accessibility
Done: landmarks (`aside`, `nav`, `main`, banner `role="note"`), `aria-current="page"` on nav, table captions, `<html lang>` synced to the language, everything keyboard-reachable, visible focus ring, reduced-motion media query, text in every status badge.
Verified by rendering at 1440, 820 and 390 px in pt-BR and en with no console errors. That pass found and fixed a nav hover contrast bug.
Not done: screen-reader testing with real assistive technology, an automated axe run, measured contrast ratios.

## Internationalisation
`pt-BR` (default fallback) and `en`. Catalogs: `src/i18n/locales/*/translation.json`, kept in key parity by a test. Number, currency and date formats use `Intl`. USD stays USD in both languages. Technical identifiers (API states, rule codes, module ids, MCP/Terraform names) are never translated.
