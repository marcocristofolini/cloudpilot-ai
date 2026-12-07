import { useTranslation } from "react-i18next";
import type { Cost, Finding, Review } from "./types";
import { Badge, Usd, TableWrap } from "./ui";

function Findings({ title, items }: { title: string; items: Finding[] }) {
  const { t } = useTranslation();
  if (items.length === 0) return null;
  return (
    <section>
      <h2>{title}</h2>
      <TableWrap label={title}>
        <table>
          <caption className="sr-only">{title}</caption>
          <thead>
            <tr>
              <th>{t("review.rule")}</th>
              <th>{t("review.severity")}</th>
              <th>{t("review.resource")}</th>
              <th>{t("review.finding")}</th>
              <th>{t("review.action")}</th>
            </tr>
          </thead>
          <tbody>
            {items.map((f, i) => (
              <tr key={`${f.code}-${f.resource}-${i}`}>
                <td>
                  <code>{f.code}</code>
                </td>
                <td>
                  <Badge kind={f.severity} />
                </td>
                <td className="break">{f.resource}</td>
                <td>
                  {f.message}
                  <details>
                    <summary>{t("review.evidence")}</summary>
                    <pre>{JSON.stringify(f.evidence, null, 2)}</pre>
                  </details>
                </td>
                <td>{f.action}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
    </section>
  );
}

export function CostView({ cost }: { cost: Cost }) {
  const { t } = useTranslation();
  return (
    <div>
      <p className="notice">{cost.disclaimer}</p>
      <p>
        {t("cost.monthly")} <strong><Usd v={cost.monthly_increase_usd} /></strong>{" "}
        {!cost.complete && <Badge kind="medium">{t("cost.incomplete", { list: cost.unpriced.join(", ") })}</Badge>}
      </p>
      <TableWrap label={t("cost.caption")}>
        <table>
          <caption className="sr-only">{t("cost.caption")}</caption>
          <thead>
            <tr>
              <th>{t("cost.resource")}</th>
              <th className="num">{t("cost.before")}</th>
              <th className="num">{t("cost.after")}</th>
              <th className="num">{t("cost.change")}</th>
              <th>{t("cost.assumption")}</th>
            </tr>
          </thead>
          <tbody>
            {cost.items.map((i) => (
              <tr key={i.address}>
                <td className="break">{i.address}</td>
                <td className="num"><Usd v={i.before_usd} /></td>
                <td className="num"><Usd v={i.after_usd} /></td>
                <td className="num">{i.status === "unpriced" ? t("enum.unpriced") : <Usd v={i.delta_usd} />}</td>
                <td>{i.assumption}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
      {cost.recommendations.length > 0 && (
        <>
          <h2>{t("cost.recommendations")}</h2>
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
  const { t } = useTranslation();
  const c = review.counts;
  return (
    <div className="review">
      <p className="notice" data-testid="source-label">
        <strong>{t("review.source")}</strong> {t(`review.sources.${review.source}`)}
      </p>
      <p>
        <Badge kind={review.status} /> <Badge kind={review.risk}>{t("detail.risk", { risk: t(`enum.${review.risk}`) })}</Badge>
      </p>
      <p className="explanation">
        {review.explanation}{" "}
        <span className="muted">({review.explained_by === "ai-gateway" ? t("review.aiWritten") : t("review.deterministic")})</span>
      </p>
      <p>{t("review.operations", c)}</p>
      {review.changes.length > 0 && (
        <TableWrap label={t("review.affected")}>
          <table>
            <caption className="sr-only">{t("review.affected")}</caption>
            <thead>
              <tr>
                <th>{t("review.resource")}</th>
                <th>{t("review.operation")}</th>
                <th>{t("review.flags")}</th>
              </tr>
            </thead>
            <tbody>
              {review.changes.map((ch) => (
                <tr key={ch.address}>
                  <td className="break">{ch.address}</td>
                  <td>{t(`review.kind.${ch.kind}`, { defaultValue: ch.kind })}</td>
                  <td>
                    {ch.critical && <Badge kind="critical">{t("review.criticalResource")}</Badge>} {ch.iam && <Badge kind="high">{t("review.iam")}</Badge>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}
      <Findings title={t("review.violations")} items={review.violations} />
      <Findings title={t("review.approvals")} items={review.approvals} />
      {review.violations.length + review.approvals.length === 0 && <p>{t("review.noFindings")}</p>}
      {review.approvals_required.length > 0 && (
        <p>{t("review.approvalsNeeded", { list: review.approvals_required.map((a) => `${a.kind} (${a.reason})`).join("; ") })}</p>
      )}
      <h2>{t("review.cost")}</h2>
      <CostView cost={review.cost} />
      {review.unavailable.length > 0 && (
        <>
          <h2>{t("review.unavailable")}</h2>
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

