import { useState, type FormEvent } from "react";
import { api } from "./api";
import { ErrorAlert, Loading, useLoad } from "./ui";

export const EXAMPLE =
  "Preciso de uma fila SQS para processamento de pagamentos, com DLQ, criptografia, retenção de 14 dias e alarmes para backlog elevado.";

export default function NewRequest({ onCreated }: { onCreated: (id: string) => void }) {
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
    const found: typeof errors = {};
    if (text.trim().length < 10) found.text = "Describe what you need in at least 10 characters.";
    if (text.length > 4000) found.text = "The request is limited to 4000 characters.";
    const app = application || apps.data?.[0]?.id;
    if (!app) found.application = "Select an application.";
    setErrors(found);
    if (Object.keys(found).length) return;
    setBusy(true);
    setApiError(null);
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
    <form onSubmit={submit} noValidate aria-label="New infrastructure request" className="card">
      <h2>New infrastructure request</h2>
      <p className="muted">
        Describe the infrastructure you need. CloudPilot picks an approved module, generates Terraform, runs policies and a cost
        estimate, and asks for approval when required. Nothing is provisioned.
      </p>
      <ErrorAlert message={apps.error ?? apiError} />
      <label htmlFor="text">What do you need?</label>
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
          {errors.text}
        </p>
      )}
      <button type="button" className="link" onClick={() => setText(EXAMPLE)}>
        Use the example request (SQS with DLQ)
      </button>
      <div className="row">
        <div>
          <label htmlFor="app">Application</label>
          <select id="app" value={application || apps.data?.[0]?.id || ""} onChange={(e) => setApplication(e.target.value)}>
            {apps.data?.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
          {errors.application && <p className="field-error">{errors.application}</p>}
        </div>
        <div>
          <label htmlFor="env">Environment</label>
          <select id="env" value={environment} onChange={(e) => setEnvironment(e.target.value)}>
            <option>dev</option>
            <option>staging</option>
            <option>prod</option>
          </select>
        </div>
        <div>
          <label htmlFor="region">Region</label>
          <select id="region" value={region} onChange={(e) => setRegion(e.target.value)}>
            <option>us-east-1</option>
            <option>us-west-2</option>
            <option>sa-east-1</option>
          </select>
        </div>
      </div>
      <button type="submit" className="primary" disabled={busy}>
        {busy ? "Analysing…" : "Create request"}
      </button>
    </form>
  );
}
