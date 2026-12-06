import { useTranslation } from "react-i18next";
import { api } from "./api";
import { RequestTable } from "./RequestTable";
import { EmptyState, ErrorAlert, Loading, PageHeader, useLoad } from "./ui";

export default function Requests({ onOpen }: { onOpen: (id: string) => void }) {
  const { t } = useTranslation();
  const { data, error, loading } = useLoad(api.listRequests);
  if (loading) return <Loading what="requests" />;
  return (
    <div className="card">
      <PageHeader title={t("requests.title")} />
      <ErrorAlert message={error} />
      {data?.length === 0 && <EmptyState>{t("requests.empty")}</EmptyState>}
      {data && data.length > 0 && <RequestTable rows={data} onOpen={onOpen} caption={t("requests.caption")} />}
    </div>
  );
}
