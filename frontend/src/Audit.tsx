import { useTranslation } from "react-i18next";
import { api } from "./api";
import { formatDateTime } from "./i18n";
import { EmptyState, ErrorAlert, Loading, PageHeader, useLoad, TableWrap } from "./ui";

export default function Audit() {
  const { t } = useTranslation();
  const { data, error, loading } = useLoad(api.audit);
  if (loading) return <Loading what="audit" />;
  return (
    <div className="page">
      <PageHeader title={t("audit.title")} intro={t("audit.intro")} />
      <ErrorAlert message={error} />
      {data?.length === 0 && <EmptyState>{t("audit.empty")}</EmptyState>}
      {data && data.length > 0 && (
        <TableWrap label={t("audit.caption")}>
          <table>
            <caption className="sr-only">{t("audit.caption")}</caption>
            <thead>
              <tr>
                <th>{t("audit.when")}</th>
                <th>{t("audit.actor")}</th>
                <th>{t("audit.action")}</th>
                <th>{t("audit.resource")}</th>
                <th>{t("audit.outcome")}</th>
              </tr>
            </thead>
            <tbody>
              {data.map((a, i) => (
                <tr key={i}>
                  <td><time dateTime={a.at}>{formatDateTime(a.at)}</time></td>
                  <td>{a.actor}</td>
                  <td><code>{a.action}</code></td>
                  <td className="break">{a.resource}</td>
                  <td>{a.outcome}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}
    </div>
  );
}
