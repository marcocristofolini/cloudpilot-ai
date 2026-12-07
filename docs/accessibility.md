# Accessibility

What was checked, how, what it found, and what is still unverified. Target: WCAG 2.2 AA for the portal.

## Checked (and how)

| Check | Method | Result |
|---|---|---|
| Automated WCAG 2.0/2.1/2.2 A + AA and best-practice rules | axe-core 4.14 in **real headless Chromium** against the running portal: 9 pages × 2 languages × desktop (1440) and mobile (390), plus all 6 request-detail tabs and the reviewer result | **0 violations** after fixes (below) |
| Same rules in CI | `frontend/src/a11y.test.tsx` (axe in jsdom) for every page in `en` and `pt-BR`, the form with validation errors, every detail tab (including the approver panel) and the review result | passes. jsdom has no layout, so **colour contrast is not checked there** |
| Colour contrast | axe `color-contrast` in the real-browser run (all text, all states rendered at the time) | no violations. Not re-measured for states that were not rendered (hover, disabled) |
| Keyboard only | Real browser: 22 consecutive Tab stops, skip link, form submit with errors | Tab order follows the visual order (skip link → nav → user/language → content). Every stop shows a 3px outline. The skip link lands on `main`. An invalid field gets `aria-invalid` and `aria-describedby` pointing at its error |
| Focus on navigation | `a11y.test.tsx` | Changing view moves focus to `main` (not on first load) |
| Touch targets | Bounding boxes at 390px | Smallest button/select is 38px high; nothing under 24px |
| Horizontal overflow | Every page and detail tab at 1440, 820 and 390px | none |
| Accessibility tree | Playwright `ariaSnapshot` of the overview | Landmarks (banner, navigation "Main", complementary "Demo notice", main), one `h1`, named controls |

The real-browser scripts (axe sweep, keyboard walk, overflow scan) were run from a scratch directory with `playwright-core` and are **not committed**; only the jsdom test is part of the repo and CI.

## Found and fixed

| Finding | Severity (axe) | Where |
|---|---|---|
| `<dl>` contained a `<p>` (invalid definition list) | serious | `Stat` (Overview, FinOps) |
| `aria-label` on request links hid their visible text | serious | `RequestTable` |
| Horizontally scrollable tables and code blocks not keyboard reachable | serious | every table, Terraform tab (mobile) |
| Demo notice outside any landmark | moderate | `App` |
| Heading levels skipped (`h2` → `h4`), brand was the page `h1` | moderate | review result, shell |
| Duplicate landmark names | moderate | review findings |
| No focus move when the view changes | usability | `App` |

## Not done / still unverified

| Item | Severity | Affected |
|---|---|---|
| **No screen reader was run** (NVDA, JAWS, VoiceOver, Orca, TalkBack). Only the accessibility tree and axe were inspected. Do not read this as screen-reader compatibility | unknown (needs a human test) | all components, especially navigation, forms, tables, status badges |
| 200% zoom / 400% reflow and WCAG text-spacing overrides not tested | unknown | all pages |
| Forced-colors / Windows high-contrast mode not tested | unknown | badges, focus ring, stat tiles |
| Tabs do not implement Home/End keys (arrows work) | low | `Tabs` |
| The demo-user `<select>` truncates long option text in the 15rem sidebar | low | `App` sidebar |
| Policies tab repeats the Cost section that also has its own tab | low (extra reading for screen-reader users) | `RequestDetail` |
| Mixed-language content (request text, policy messages from the API) is not marked with `lang` | low | tables, review result |

The app has **no dialogs or modals** (approve/reject act immediately), so there was nothing to test for focus trapping. Status is always conveyed by text as well as colour (badges carry their label).

## Reproduce

```bash
cd frontend && npm test    # includes a11y.test.tsx (jsdom: structure, names, landmarks, focus; no contrast)
```
