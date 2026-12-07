import { useTranslation } from "react-i18next";
import { api } from "./api";
import { formatNumber } from "./i18n";
import { EmptyState, ErrorAlert, Loading, PageHeader, useLoad, TableWrap } from "./ui";

export default function AIGateway() {
  const { t } = useTranslation();
  const { data, error, loading } = useLoad(api.aiUsage);
  if (loading) return <Loading what="usage" />;
  return (
    <div className="page">
      <PageHeader title={t("ai.title")} intro={t("ai.intro")} />
      <ErrorAlert message={error} />
      {data && data.usage.length === 0 && <EmptyState>{t("ai.empty")}</EmptyState>}
      {data && data.usage.length > 0 && (
        <TableWrap label={t("ai.caption")}>
          <table>
            <caption className="sr-only">{t("ai.caption")}</caption>
            <thead>
              <tr>
                <th>{t("ai.agent")}</th>
                <th>{t("ai.outcome")}</th>
                <th className="num">{t("ai.calls")}</th>
                <th className="num">{t("ai.tokens")}</th>
              </tr>
            </thead>
            <tbody>
              {data.usage.map((u) => (
                <tr key={u.agent + u.outcome}>
                  <td>{u.agent}</td>
                  <td>
                    <code>{u.outcome}</code>
                  </td>
                  <td className="num">{formatNumber(u.calls)}</td>
                  <td className="num">{formatNumber(u.tokens)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}
      <p className="muted">{t("ai.note")}</p>
    </div>
  );
}
