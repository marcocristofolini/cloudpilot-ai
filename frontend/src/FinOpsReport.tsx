import { useTranslation } from "react-i18next";
import { api } from "./api";
import { EmptyState, ErrorAlert, Loading, PageHeader, Stat, Usd, useLoad, TableWrap } from "./ui";

export default function FinOpsReport() {
  const { t } = useTranslation();
  const { data, error, loading } = useLoad(api.finopsReport);
  if (loading) return <Loading what="report" />;
  return (
    <div className="page">
      <PageHeader title={t("finops.title", { team: data?.team ?? "" })} />
      <ErrorAlert message={error} />
      {data && (
        <>
          <p className="notice">{data.note}</p>
          <dl className="stats">
            <Stat label={t("finops.budget")} value={<Usd v={data.monthly_budget_usd} />} />
            <Stat label={t("finops.committed")} value={<Usd v={data.committed_usd} />} />
            <Stat label={t("finops.remaining")} value={<Usd v={data.remaining_usd} />} tone={data.remaining_usd < 0 ? "bad" : undefined} />
          </dl>
          <p className="muted">{t("finops.limit")}</p>
          {data.applications.length === 0 ? (
            <EmptyState>{t("finops.empty")}</EmptyState>
          ) : (
            <TableWrap label={t("finops.caption")}>
              <table>
                <caption className="sr-only">{t("finops.caption")}</caption>
                <thead>
                  <tr>
                    <th>{t("finops.application")}</th>
                    <th className="num">{t("finops.requests")}</th>
                    <th className="num">{t("finops.increase")}</th>
                  </tr>
                </thead>
                <tbody>
                  {data.applications.map((a) => (
                    <tr key={a.application}>
                      <td>{a.application}</td>
                      <td className="num">{a.requests}</td>
                      <td className="num">
                        <Usd v={a.monthly_increase_usd} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
          )}
        </>
      )}
    </div>
  );
}
