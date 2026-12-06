import { useTranslation } from "react-i18next";
import { api } from "./api";
import { RequestTable } from "./RequestTable";
import { EmptyState, ErrorAlert, Loading, PageHeader, useLoad } from "./ui";

export default function Approvals({ onOpen }: { onOpen: (id: string) => void }) {
  const { t } = useTranslation();
  const { data, error, loading } = useLoad(api.listRequests);
  if (loading) return <Loading what="requests" />;
  const waiting = (data ?? []).filter((r) => r.state === "Awaiting Approval");
  return (
    <div className="card">
      <PageHeader title={t("approvals.title")} intro={t("approvals.intro")} />
      <ErrorAlert message={error} />
      {data && waiting.length === 0 && <EmptyState>{t("approvals.empty")}</EmptyState>}
      {waiting.length > 0 && <RequestTable rows={waiting} onOpen={onOpen} caption={t("approvals.caption")} />}
    </div>
  );
}
