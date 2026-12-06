import { useState, type FormEvent } from "react";
import { api } from "./api";
import { ReviewResult } from "./ReviewResult";
import type { Review } from "./types";
import { ErrorAlert, useLoad } from "./ui";

export default function Reviewer() {
  const fixtures = useLoad(api.fixtures);
  const [fixture, setFixture] = useState("");
  const [pasted, setPasted] = useState("");
  const [result, setResult] = useState<Review | null>(null);
  const [error, setError] = useState<string | null>(null);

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
          setError("The pasted text is not valid JSON.");
          return;
        }
        setResult(await api.review({ plan }));
      } else {
        const name = fixture || fixtures.data?.[0];
        if (!name) return setError("Select a fixture or paste a plan.");
        setResult(await api.review({ fixture: name }));
      }
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <div className="card">
      <h2>Terraform plan reviewer</h2>
      <p className="muted">
        Analyses a <code>terraform show -json</code> plan with the same deterministic policies used for requests. Fixtures are
        hand-written examples; pasted plans are analysed as-is with unverified provenance.
      </p>
      <form onSubmit={run} aria-label="Plan reviewer">
        <label htmlFor="fixture">Fixture</label>
        <select id="fixture" value={fixture || fixtures.data?.[0] || ""} onChange={(e) => setFixture(e.target.value)}>
          {fixtures.data?.map((f) => (
            <option key={f}>{f}</option>
          ))}
        </select>
        <label htmlFor="plan">…or paste plan JSON (takes precedence when filled)</label>
        <textarea id="plan" rows={6} value={pasted} onChange={(e) => setPasted(e.target.value)} />
        <button type="submit" className="primary">
          Analyse plan
        </button>
      </form>
      <ErrorAlert message={error ?? fixtures.error} />
      {result && <ReviewResult review={result} />}
    </div>
  );
}
