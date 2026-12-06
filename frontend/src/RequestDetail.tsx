import { useState } from "react";
import { Trans, useTranslation } from "react-i18next";
import { api } from "./api";
import { formatDateTime } from "./i18n";
import { CostView, ReviewResult } from "./ReviewResult";
import type { Me, RequestDetail as Detail } from "./types";
import { Badge, ErrorAlert, Loading, Tabs, useLoad } from "./ui";

function NextStep({ r }: { r: Detail }) {
  const { t } = useTranslation();
  if (r.state === "Awaiting Approval") return <p>{t("detail.nextAwaiting")}</p>;
  if (r.state === "Rejected") return <p>{t("detail.rejected", { reason: r.reason })}</p>;
  if (r.state === "Completed")
    return (
      <>
        <p>
          <Trans i18nKey="detail.completed" components={{ strong: <strong /> }} />
        </p>
        {r.pr?.status === "created" ? (
          <p>
            {t("detail.prCreated")} <a href={r.pr.url}>{r.pr.url}</a>
          </p>
        ) : (
          <p>{t("detail.prUnavailable", { reason: r.pr?.reason ?? t("detail.prNotCreated") })}</p>
        )}
      </>
    );
  return <p>{t("detail.state", { state: t(`enum.${r.state}`) })}</p>;
}

function ApprovalPanel({ r, me, onDone }: { r: Detail; me: Me; onDone: () => void }) {
  const { t } = useTranslation();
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
        {t("detail.stateLabel")} <Badge kind={r.state} />
      </p>
      {needed.length > 0 ? (
        <ul>
          {needed.map((a) => (
            <li key={a.kind}>{t("detail.approvalKind", { kind: a.kind, reason: a.reason })}</li>
          ))}
        </ul>
      ) : (
        <p>{t("detail.noApprovalNeeded")}</p>
      )}
      <ErrorAlert message={error} />
      {r.state === "Awaiting Approval" && !canDecide && (
        <p className="muted">{me.role !== "approver" ? t("detail.onlyApprovers") : t("detail.ownRequest")}</p>
      )}
      {canDecide && (
        <div>
          <label htmlFor="comment">{t("detail.comment")}</label>
          <input id="comment" value={comment} onChange={(e) => setComment(e.target.value)} maxLength={500} />
          <div className="row">
            <button className="primary" disabled={busy} onClick={() => decide(true)}>
              {t("detail.approve")}
            </button>
            <button disabled={busy} onClick={() => decide(false)}>
              {t("detail.reject")}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export default function RequestDetail({ id, me }: { id: string; me: Me }) {
  const { t } = useTranslation();
  const { data: r, error, loading, reload } = useLoad(() => api.getRequest(id), [id]);
  if (loading) return <Loading what="request" />;
  if (error || !r) return <ErrorAlert message={error ?? t("detail.notFound")} />;
  return (
    <div className="card">
      <h2>
        {t("detail.title", { id: r.id.slice(0, 8) })} <Badge kind={r.state} />{" "}
        {r.risk && <Badge kind={r.risk}>{t("detail.risk", { risk: t(`enum.${r.risk}`) })}</Badge>}
      </h2>
      <Tabs
        label={t("detail.sections")}
        tabs={[
          {
            id: "overview",
            label: t("detail.tabs.overview"),
            content: (
              <div>
                <h3>{t("detail.original")}</h3>
                <blockquote>{r.text}</blockquote>
                <h3>{t("detail.interpretation")}</h3>
                {r.module_id ? (
                  <>
                    <p>
                      {t("detail.module")}: <code>{r.module_id}</code> v{r.module_version} · {r.application} · {r.environment} · {r.region}
                    </p>
                    <div className="table-wrap">
                      <table>
                        <caption className="sr-only">{t("detail.parameters")}</caption>
                        <thead>
                          <tr>
                            <th>{t("detail.parameters")}</th>
                            <th>→</th>
                          </tr>
                        </thead>
                        <tbody>
                          {Object.entries(r.params ?? {}).map(([k, v]) => (
                            <tr key={k}>
                              <td>{k}</td>
                              <td>{typeof v === "object" ? JSON.stringify(v) : String(v)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    {r.validation && (
                      <p className="muted">
                        {t("detail.validation")}: {r.validation.status}
                        {r.validation.status === "skipped" && r.validation.reason ? ` (${r.validation.reason})` : ""}
                      </p>
                    )}
                  </>
                ) : (
                  <p>{t("detail.noModule")}</p>
                )}
                <NextStep r={r} />
              </div>
            ),
          },
          {
            id: "terraform",
            label: t("detail.tabs.terraform"),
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
                <p className="muted">{t("detail.terraformNote")}</p>
              </div>
            ) : (
              <p>{t("detail.noTerraform")}</p>
            ),
          },
          { id: "policies", label: t("detail.tabs.policies"), content: r.review ? <ReviewResult review={r.review} /> : <p>{t("detail.noReview")}</p> },
          { id: "cost", label: t("detail.tabs.cost"), content: r.finops ? <CostView cost={r.finops} /> : <p>{t("detail.noEstimate")}</p> },
          { id: "approval", label: t("detail.tabs.approval"), content: <ApprovalPanel r={r} me={me} onDone={reload} /> },
          {
            id: "history",
            label: t("detail.tabs.history"),
            content: (
              <ol className="timeline">
                {r.transitions.map((tr, i) => (
                  <li key={i}>
                    <strong>
                      {tr.from} → {tr.to}
                    </strong>{" "}
                    {t("detail.by", { actor: tr.actor, kind: tr.actor_kind })} · <time dateTime={tr.at}>{formatDateTime(tr.at)}</time>
                    <br />
                    <span className="muted">{tr.reason}</span>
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
