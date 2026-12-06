import type { Cost, Finding, Review } from "./types";
import { Badge, usd } from "./ui";

const SOURCE_LABEL: Record<Review["source"], string> = {
  fixture: "Fixture analysis (hand-written plan, not a real terraform plan)",
  "user-supplied-plan": "User-supplied plan (provenance not verified)",
  "synthetic-from-catalog": "Preview mirrored from the approved module (not a real terraform plan)",
};
const STATUS_LABEL: Record<Review["status"], string> = {
  blocked: "Blocked by policy",
  needs_approval: "Human approval required",
  auto_approved: "Automatic validation passed",
};

function Findings({ title, items }: { title: string; items: Finding[] }) {
  if (items.length === 0) return null;
  return (
    <section aria-label={title}>
      <h4>{title}</h4>
      <table>
        <caption className="sr-only">{title}</caption>
        <thead>
          <tr>
            <th>Rule</th>
            <th>Severity</th>
            <th>Resource</th>
            <th>Finding</th>
            <th>Recommended action</th>
          </tr>
        </thead>
        <tbody>
          {items.map((f, i) => (
            <tr key={`${f.code}-${f.resource}-${i}`}>
              <td>
                <code>{f.code}</code>
              </td>
              <td>
                <Badge kind={f.severity}>{f.severity}</Badge>
              </td>
              <td className="break">{f.resource}</td>
              <td>
                {f.message}
                <details>
                  <summary>Evidence</summary>
                  <pre>{JSON.stringify(f.evidence, null, 2)}</pre>
                </details>
              </td>
              <td>{f.action}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

export function CostView({ cost }: { cost: Cost }) {
  return (
    <div>
      <p className="notice">{cost.disclaimer}</p>
      <p>
        Estimated monthly change: <strong>{usd(cost.monthly_increase_usd)}</strong>{" "}
        {!cost.complete && <Badge kind="medium">incomplete: no price for {cost.unpriced.join(", ")}</Badge>}
      </p>
      <table>
        <caption className="sr-only">Cost per resource</caption>
        <thead>
          <tr>
            <th>Resource</th>
            <th>Before</th>
            <th>After</th>
            <th>Change</th>
            <th>Assumption</th>
          </tr>
        </thead>
        <tbody>
          {cost.items.map((i) => (
            <tr key={i.address}>
              <td className="break">{i.address}</td>
              <td>{usd(i.before_usd)}</td>
              <td>{usd(i.after_usd)}</td>
              <td>{i.status === "unpriced" ? "unpriced" : usd(i.delta_usd)}</td>
              <td>{i.assumption}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {cost.recommendations.length > 0 && (
        <>
          <h4>Recommendations</h4>
          <ul>
            {cost.recommendations.map((r) => (
              <li key={r.resource + r.recommendation}>
                <strong>{r.recommendation}</strong> ({r.resource}): {r.justification}
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

export function ReviewResult({ review }: { review: Review }) {
  const c = review.counts;
  return (
    <div className="review">
      <p className="notice" data-testid="source-label">
        <strong>Source:</strong> {SOURCE_LABEL[review.source]}
      </p>
      <p>
        <Badge kind={review.status}>{STATUS_LABEL[review.status]}</Badge> <Badge kind={review.risk}>risk: {review.risk}</Badge>
      </p>
      <p className="explanation">
        {review.explanation} <span className="muted">({review.explained_by === "ai-gateway" ? "AI-written, evidence-checked" : "deterministic summary"})</span>
      </p>
      <p>
        Operations: {c.create} create, {c.update} update, {c.delete} delete, {c.replace} replace
      </p>
      {review.changes.length > 0 && (
        <table>
          <caption className="sr-only">Affected resources</caption>
          <thead>
            <tr>
              <th>Resource</th>
              <th>Operation</th>
              <th>Flags</th>
            </tr>
          </thead>
          <tbody>
            {review.changes.map((ch) => (
              <tr key={ch.address}>
                <td className="break">{ch.address}</td>
                <td>{ch.kind}</td>
                <td>
                  {ch.critical && <Badge kind="critical">critical resource</Badge>} {ch.iam && <Badge kind="high">IAM</Badge>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <Findings title="Policy violations (blocking)" items={review.violations} />
      <Findings title="Approval required" items={review.approvals} />
      {review.violations.length + review.approvals.length === 0 && <p>No policy findings.</p>}
      {review.approvals_required.length > 0 && (
        <p>
          Approvals needed: {review.approvals_required.map((a) => `${a.kind} (${a.reason})`).join("; ")}
        </p>
      )}
      <h4>Cost</h4>
      <CostView cost={review.cost} />
      {review.unavailable.length > 0 && (
        <>
          <h4>Not available</h4>
          <ul>
            {review.unavailable.map((u) => (
              <li key={u}>{u}</li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
