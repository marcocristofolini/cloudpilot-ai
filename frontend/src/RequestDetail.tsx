import { useState } from "react";
import { api } from "./api";
import { CostView, ReviewResult } from "./ReviewResult";
import type { Me, RequestDetail as Detail } from "./types";
import { Badge, ErrorAlert, Loading, Tabs, useLoad } from "./ui";

function NextStep({ r }: { r: Detail }) {
  if (r.state === "Awaiting Approval") return <p>Next step: an approver from your team (other than the requester) must approve or reject.</p>;
  if (r.state === "Rejected") return <p>Rejected: {r.reason}</p>;
  if (r.state === "Completed")
    return (
      <>
        <p>
          Preparation and validation are finished. <strong>Nothing was provisioned</strong> — “Completed” never means deployed.
        </p>
        {r.pr?.status === "created" ? (
          <p>
            Pull request: <a href={r.pr.url}>{r.pr.url}</a>
          </p>
        ) : (
          <p>Pull request unavailable: {r.pr?.reason ?? "not created"}.</p>
        )}
      </>
    );
  return <p>State: {r.state}</p>;
}

function ApprovalPanel({ r, me, onDone }: { r: Detail; me: Me; onDone: () => void }) {
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const needed = r.review?.approvals_required ?? [];

  async function decide(approve: boolean) {
    setBusy(true);
    setError(null);
    try {
      await (approve ? api.approve : api.reject)(r.id, comment);
      onDone();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const canDecide = r.state === "Awaiting Approval" && me.role === "approver" && me.username !== r.requester;
  return (
    <div>
      <p>
        State: <Badge kind={r.state}>{r.state}</Badge>
      </p>
      {needed.length > 0 ? (
        <ul>
          {needed.map((a) => (
            <li key={a.kind}>
              <strong>{a.kind}</strong> approval: {a.reason}
            </li>
          ))}
        </ul>
      ) : (
        <p>No approval was required (clean review, low criticality).</p>
      )}
      <ErrorAlert message={error} />
      {r.state === "Awaiting Approval" && !canDecide && (
        <p className="muted">
          {me.role !== "approver"
            ? "Only approvers of the requesting team can decide. Switch the demo user to an approver."
            : "You cannot approve your own request."}
        </p>
      )}
      {canDecide && (
        <div>
          <label htmlFor="comment">Comment</label>
          <input id="comment" value={comment} onChange={(e) => setComment(e.target.value)} maxLength={500} />
          <div className="row">
            <button className="primary" disabled={busy} onClick={() => decide(true)}>
              Approve
            </button>
            <button disabled={busy} onClick={() => decide(false)}>
              Reject
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export default function RequestDetail({ id, me }: { id: string; me: Me }) {
  const { data: r, error, loading, reload } = useLoad(() => api.getRequest(id), [id]);
  if (loading) return <Loading what="request" />;
  if (error || !r) return <ErrorAlert message={error ?? "Request not found"} />;
  return (
    <div className="card">
      <h2>
        Request {r.id.slice(0, 8)} <Badge kind={r.state}>{r.state}</Badge> {r.risk && <Badge kind={r.risk}>risk: {r.risk}</Badge>}
      </h2>
      <Tabs
        tabs={[
          {
            id: "overview",
            label: "Overview",
            content: (
              <div>
                <h3>Original request</h3>
                <blockquote>{r.text}</blockquote>
                <h3>Interpretation</h3>
                {r.module_id ? (
                  <>
                    <p>
                      Approved module: <code>{r.module_id}</code> v{r.module_version} · {r.application} · {r.environment} · {r.region}
                    </p>
                    <table>
                      <caption className="sr-only">Module parameters</caption>
                      <thead>
                        <tr>
                          <th>Parameter</th>
                          <th>Value</th>
                        </tr>
                      </thead>
                      <tbody>
                        {Object.entries(r.params ?? {}).map(([k, v]) => (
                          <tr key={k}>
                            <td>{k}</td>
                            <td>{String(v)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    {r.validation && <p>Terraform validation: <strong>{r.validation.status}</strong>{r.validation.reason ? ` (${r.validation.reason})` : ""}</p>}
                  </>
                ) : (
                  <p>No approved module was selected.</p>
                )}
                <NextStep r={r} />
              </div>
            ),
          },
          {
            id: "terraform",
            label: "Terraform",
            content: r.files ? (
              <div>
                {Object.entries(r.files).map(([path, body]) => (
                  <section key={path}>
                    <h3>
                      <code>{path}</code>
                    </h3>
                    <pre>{body}</pre>
                  </section>
                ))}
                <p className="muted">Generated from the approved module templates. Not applied.</p>
              </div>
            ) : (
              <p>No Terraform was generated for this request.</p>
            ),
          },
          { id: "policies", label: "Policies & risk", content: r.review ? <ReviewResult review={r.review} /> : <p>No review available.</p> },
          { id: "cost", label: "Cost", content: r.finops ? <CostView cost={r.finops} /> : <p>No estimate available.</p> },
          { id: "approval", label: "Approval", content: <ApprovalPanel r={r} me={me} onDone={reload} /> },
          {
            id: "history",
            label: "History",
            content: (
              <ol className="timeline">
                {r.transitions.map((t, i) => (
                  <li key={i}>
                    <strong>
                      {t.from} → {t.to}
                    </strong>{" "}
                    by {t.actor} ({t.actor_kind}) · <time dateTime={t.at}>{new Date(t.at).toLocaleString()}</time>
                    <br />
                    <span className="muted">{t.reason}</span>
                  </li>
                ))}
              </ol>
            ),
          },
        ]}
      />
    </div>
  );
}
