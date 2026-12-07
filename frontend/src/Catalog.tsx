import { useTranslation } from "react-i18next";
import { api } from "./api";
import { Badge, ErrorAlert, Loading, PageHeader, useLoad } from "./ui";

export default function Catalog() {
  const { t } = useTranslation();
  const { data, error, loading } = useLoad(api.catalog);
  if (loading) return <Loading what="catalog" />;
  return (
    <div className="page">
      <PageHeader title={t("catalog.title")} intro={t("catalog.intro")} />
      <ErrorAlert message={error} />
      <div className="grid">
        {data?.map((m) => (
          <article key={m.id} className="module" aria-labelledby={`m-${m.id}`}>
            <h2 id={`m-${m.id}`}>{m.name}</h2>
            <p className="muted">
              <code>{m.id}</code> · {t("catalog.version")} {m.version}
            </p>
            <p>{m.description}</p>
            <dl className="facts">
              <dt>{t("catalog.resource")}</dt>
              <dd><code>{m.resource_type}</code></dd>
              <dt>{t("catalog.criticality")}</dt>
              <dd><Badge kind={m.criticality} /></dd>
              <dt>{t("catalog.regions")}</dt>
              <dd>{m.allowed_regions.join(", ")}</dd>
              <dt>{t("catalog.tags")}</dt>
              <dd>{m.required_tags.join(", ")}</dd>
            </dl>
            <h3>{t("catalog.rules")}</h3>
            <ul>
              {m.security_rules.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          </article>
        ))}
      </div>
    </div>
  );
}
