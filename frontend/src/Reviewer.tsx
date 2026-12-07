import { useState, type FormEvent } from "react";
import { Trans, useTranslation } from "react-i18next";
import { api } from "./api";
import { ReviewResult } from "./ReviewResult";
import type { Review } from "./types";
import { ErrorAlert, PageHeader, useLoad } from "./ui";

export default function Reviewer() {
  const { t } = useTranslation();
  const fixtures = useLoad(api.fixtures);
  const [fixture, setFixture] = useState("");
  const [pasted, setPasted] = useState("");
  const [result, setResult] = useState<Review | null>(null);
  const [error, setError] = useState<"badJson" | "pick" | string | null>(null);

  async function run(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setResult(null);
    try {
      if (pasted.trim()) {
        let plan: unknown;
        try {
          plan = JSON.parse(pasted);
        } catch {
          setError("badJson");
          return;
        }
        setResult(await api.review({ plan }));
      } else {
        const name = fixture || fixtures.data?.[0];
        if (!name) return setError("pick");
        setResult(await api.review({ fixture: name }));
      }
    } catch (err) {
      setError((err as Error).message);
    }
  }
  const message = error === "badJson" || error === "pick" ? t(`review.${error}`) : error;

  return (
    <div className="page">
      <PageHeader title={t("review.title")} intro={<Trans i18nKey="review.intro" components={{ code: <code /> }} />} />
      <form onSubmit={run} aria-label={t("review.form")} className="panel">
        <label htmlFor="fixture">{t("review.fixture")}</label>
        <select id="fixture" value={fixture || fixtures.data?.[0] || ""} onChange={(e) => setFixture(e.target.value)}>
          {fixtures.data?.map((f) => (
            <option key={f}>{f}</option>
          ))}
        </select>
        <label htmlFor="plan">{t("review.paste")}</label>
        <textarea id="plan" rows={6} value={pasted} onChange={(e) => setPasted(e.target.value)} />
        <button type="submit" className="primary">
          {t("review.run")}
        </button>
      </form>
      <ErrorAlert message={message ?? fixtures.error} />
      {result && <ReviewResult review={result} />}
    </div>
  );
}
