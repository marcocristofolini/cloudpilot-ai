import { useEffect, useId, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { formatUsd } from "./i18n";

export function useLoad<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [state, setState] = useState<{ data?: T; error?: string }>({});
  const [n, setN] = useState(0);
  useEffect(() => {
    let cancelled = false;
    fn()
      .then((data) => !cancelled && setState({ data }))
      .catch((e: Error) => !cancelled && setState({ error: e.message }));
    return () => {
      cancelled = true;
    };
    // fn is recreated on every render; callers pass the values it depends on in `deps`.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, n]);
  return { ...state, loading: state.data === undefined && state.error === undefined, reload: () => setN((x) => x + 1) };
}

export const ErrorAlert = ({ message }: { message?: string | null }) =>
  message ? (
    <div role="alert" className="alert">
      {message}
    </div>
  ) : null;

export function Loading({ what }: { what: string }) {
  const { t } = useTranslation();
  return (
    <p role="status" className="muted">
      {t("app.loading", { what: t(`app.what.${what}`) })}
    </p>
  );
}

export function PageHeader({ title, intro, actions }: { title: string; intro?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="page-head">
      <div>
        <h1>{title}</h1>
        {intro && <p className="muted">{intro}</p>}
      </div>
      {actions}
    </header>
  );
}

/** Scrollable table container. Keyboard users need focus on it to scroll (WCAG 2.1.1), so it is focusable and named. */
export function TableWrap({ label, children }: { label: string; children: ReactNode }) {
  return (
    // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- scrollable region must be keyboard reachable
    <div className="table-wrap" role="region" aria-label={label} tabIndex={0}>
      {children}
    </div>
  );
}

export const EmptyState = ({ children, action }: { children: ReactNode; action?: ReactNode }) => (
  <div className="empty">
    <p>{children}</p>
    {action}
  </div>
);

/** Status badge. `kind` drives the colour; the visible text is translated from enum.<kind> (falls back to the raw value). */
export function Badge({ kind, children }: { kind: string; children?: ReactNode }) {
  const { t } = useTranslation();
  return <span className={`badge badge-${kind.toLowerCase().replace(/\s+/g, "-")}`}>{children ?? t(`enum.${kind}`, { defaultValue: kind })}</span>;
}

/** USD amount in the UI locale's number format; null/undefined is "n/a", never 0. */
export function Usd({ v }: { v: number | null | undefined }) {
  const { t } = useTranslation();
  return <>{v === null || v === undefined ? t("enum.na") : formatUsd(v)}</>;
}

export function Stat({ label, value, hint, tone }: { label: string; value: ReactNode; hint?: string; tone?: "warn" | "bad" | "ok" }) {
  return (
    <div className={`stat ${tone ? `stat-${tone}` : ""}`}>
      <dt>{label}</dt>
      <dd>{value}</dd>
      {hint && <dd className="muted hint">{hint}</dd>}
    </div>
  );
}

export function Tabs({ tabs, label }: { tabs: { id: string; label: string; content: ReactNode }[]; label: string }) {
  const [active, setActive] = useState(tabs[0].id);
  const base = useId();
  const move = (e: React.KeyboardEvent, i: number) => {
    const d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!d) return;
    const next = tabs[(i + d + tabs.length) % tabs.length].id;
    setActive(next);
    document.getElementById(`${base}-tab-${next}`)?.focus();
  };
  return (
    <div>
      <div role="tablist" aria-label={label} className="tabs">
        {tabs.map((t, i) => (
          <button
            key={t.id}
            role="tab"
            id={`${base}-tab-${t.id}`}
            aria-selected={active === t.id}
            aria-controls={`${base}-panel-${t.id}`}
            tabIndex={active === t.id ? 0 : -1}
            onClick={() => setActive(t.id)}
            onKeyDown={(e) => move(e, i)}
          >
            {t.label}
          </button>
        ))}
      </div>
      {tabs.map((t) => (
        <div
          key={t.id}
          role="tabpanel"
          id={`${base}-panel-${t.id}`}
          aria-labelledby={`${base}-tab-${t.id}`}
          hidden={active !== t.id}
          tabIndex={0}
        >
          {active === t.id && t.content}
        </div>
      ))}
    </div>
  );
}
