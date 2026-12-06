import { useTranslation } from "react-i18next";
import { api } from "./api";
import { formatNumber } from "./i18n";
import { RequestTable } from "./RequestTable";
import { EmptyState, ErrorAlert, Loading, PageHeader, Stat, Usd, useLoad } from "./ui";

/** Every number here comes from an API call; nothing is hard-coded. */
export default function Overview({ onOpen, onNew, onApprovals, canApprove }: { onOpen: (id: string) => void; onNew: () => void; onApprovals: () => void; canApprove: boolean }) {
  const { t } = useTranslation();
  const reqs = useLoad(api.listRequests);
  const counts = useLoad(api.requestCounts);
  const ai = useLoad(api.aiUsage);
  const fin = useLoad(api.finopsReport);
  if (reqs.loading) return <Loading what="requests" />;
  const rows = reqs.data ?? [];
  const count = (s: string) => counts.data?.[s] ?? 0;
  const total = Object.values(counts.data ?? {}).reduce((a, b) => a + b, 0);
  const awaiting = count("Awaiting Approval");
  const aiCalls = ai.data?.usage.reduce((n, u) => n + u.calls, 0);
  const aiFailed = ai.data?.usage.filter((u) => u.outcome.startsWith("failed")).reduce((n, u) => n + u.calls, 0);
  return (
    <div className="card">
      <PageHeader title={t("overview.title")} intro={t("overview.intro")} />
      <ErrorAlert message={reqs.error ?? counts.error ?? ai.error ?? fin.error} />
      {canApprove && awaiting > 0 && (
        <p className="notice">
          {t("overview.needsYou", { count: awaiting })}{" "}
          <button className="link" onClick={onApprovals}>{t("overview.reviewNow")}</button>
        </p>
      )}
      <dl className="stats">
        <Stat label={t("overview.awaiting")} value={formatNumber(awaiting)} hint={t("overview.awaitingHint")} tone={awaiting ? "warn" : undefined} />
        <Stat label={t("overview.blocked")} value={formatNumber(count("Rejected"))} tone={count("Rejected") ? "bad" : undefined} />
        <Stat label={t("overview.completed")} value={formatNumber(count("Completed"))} />
        <Stat label={t("overview.total")} value={formatNumber(total)} />
        <Stat label={t("overview.monthlyChange")} value={fin.data ? <Usd v={fin.data.committed_usd} /> : "…"} hint={t("app.noteDemoData")} />
        <Stat label={t("overview.aiCalls")} value={aiCalls === undefined ? "…" : formatNumber(aiCalls)} />
        <Stat label={t("overview.aiFailures")} value={aiFailed === undefined ? "…" : formatNumber(aiFailed)} tone={aiFailed ? "bad" : undefined} />
      </dl>
      <h3>{t("overview.recent")}</h3>
      {rows.length === 0 ? (
        <EmptyState action={<button className="primary" onClick={onNew}>{t("overview.createFirst")}</button>}>{t("overview.noRequests")}</EmptyState>
      ) : (
        <RequestTable rows={rows.slice(0, 5)} onOpen={onOpen} caption={t("overview.recent")} />
      )}
    </div>
  );
}
