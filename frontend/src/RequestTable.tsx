import { useTranslation } from "react-i18next";
import type { RequestSummary } from "./types";
import { Badge, Usd, TableWrap } from "./ui";

/** Shared by Requests, Approvals and Overview. */
export function RequestTable({ rows, onOpen, caption }: { rows: RequestSummary[]; onOpen: (id: string) => void; caption: string }) {
  const { t } = useTranslation();
  return (
    <TableWrap label={caption}>
      <table>
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            <th>{t("requests.request")}</th>
            <th>{t("requests.application")}</th>
            <th>{t("requests.module")}</th>
            <th>{t("requests.state")}</th>
            <th>{t("requests.risk")}</th>
            <th>{t("requests.cost")}</th>
            <th>{t("requests.requester")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td>
                <button className="link" onClick={() => onOpen(r.id)}>
                  {r.text.length > 60 ? `${r.text.slice(0, 60)}…` : r.text}
                  <span className="sr-only"> ({r.id.slice(0, 8)})</span>
                </button>
              </td>
              <td>{r.application}</td>
              <td>{r.module_id ?? "—"}</td>
              <td>
                <Badge kind={r.state} />
              </td>
              <td>{r.risk ? <Badge kind={r.risk} /> : "—"}</td>
              <td>
                <Usd v={r.monthly_increase_usd} />
              </td>
              <td>{r.requester}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableWrap>
  );
}
