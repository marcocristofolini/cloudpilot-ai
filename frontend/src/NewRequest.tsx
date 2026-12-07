import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { api } from "./api";
import { ErrorAlert, Loading, PageHeader, useLoad } from "./ui";

export default function NewRequest({ onCreated }: { onCreated: (id: string) => void }) {
  const { t } = useTranslation();
  const apps = useLoad(api.applications);
  const [text, setText] = useState("");
  const [application, setApplication] = useState("");
  const [environment, setEnvironment] = useState("dev");
  const [region, setRegion] = useState("us-east-1");
  const [errors, setErrors] = useState<{ text?: string; application?: string }>({});
  const [apiError, setApiError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const found: { text?: "errShort" | "errLong"; application?: "errApp" } = {};
    if (text.trim().length < 10) found.text = "errShort";
    if (text.length > 4000) found.text = "errLong";
    const app = application || apps.data?.[0]?.id;
    if (!app) found.application = "errApp";
    setErrors(found); // stored as keys so the messages follow a language switch
    setApiError(null);
    if (Object.keys(found).length) return;
    setBusy(true);
    try {
      const r = await api.createRequest({ text: text.trim(), application_id: app!, environment, region });
      onCreated(r.id);
    } catch (err) {
      setApiError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (apps.loading) return <Loading what="applications" />;
  return (
    <form onSubmit={submit} noValidate aria-label={t("new.title")} className="page panel">
      <PageHeader title={t("new.title")} intro={t("new.intro")} />
      <ErrorAlert message={apps.error ?? apiError} />
      <label htmlFor="text">{t("new.what")}</label>
      <textarea
        id="text"
        rows={5}
        value={text}
        onChange={(e) => setText(e.target.value)}
        aria-invalid={!!errors.text}
        aria-describedby={errors.text ? "text-err" : undefined}
      />
      {errors.text && (
        <p id="text-err" className="field-error">
          {t(`new.${errors.text}`)}
        </p>
      )}
      <button type="button" className="link" onClick={() => setText(t("new.example"))}>
        {t("new.useExample")}
      </button>
      <div className="row">
        <div>
          <label htmlFor="app">{t("new.application")}</label>
          <select id="app" value={application || apps.data?.[0]?.id || ""} onChange={(e) => setApplication(e.target.value)}>
            {apps.data?.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
          {errors.application && <p className="field-error">{t(`new.${errors.application}`)}</p>}
        </div>
        <div>
          <label htmlFor="env">{t("new.environment")}</label>
          <select id="env" value={environment} onChange={(e) => setEnvironment(e.target.value)}>
            <option>dev</option>
            <option>staging</option>
            <option>prod</option>
          </select>
        </div>
        <div>
          <label htmlFor="region">{t("new.region")}</label>
          <select id="region" value={region} onChange={(e) => setRegion(e.target.value)}>
            <option>us-east-1</option>
            <option>us-west-2</option>
            <option>sa-east-1</option>
          </select>
        </div>
      </div>
      <button type="submit" className="primary" disabled={busy}>
        {busy ? t("new.busy") : t("new.submit")}
      </button>
    </form>
  );
}
