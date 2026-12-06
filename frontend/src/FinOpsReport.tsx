import { api } from "./api";
import { ErrorAlert, Loading, useLoad, usd } from "./ui";

export default function FinOpsReport() {
  const { data, error, loading } = useLoad(api.finopsReport);
  if (loading) return <Loading what="report" />;
  return (
    <div className="card">
      <h2>FinOps — team {data?.team}</h2>
      <ErrorAlert message={error} />
      {data && (
        <>
          <p className="notice">{data.note}</p>
          <p>
            Budget {usd(data.monthly_budget_usd)} · committed {usd(data.committed_usd)} · remaining {usd(data.remaining_usd)}
          </p>
          <table>
            <caption className="sr-only">Cost by application</caption>
            <thead>
              <tr>
                <th>Application</th>
                <th>Completed requests</th>
                <th>Monthly increase (demo estimate)</th>
              </tr>
            </thead>
            <tbody>
              {data.applications.length === 0 && (
                <tr>
                  <td colSpan={3}>No completed requests yet.</td>
                </tr>
              )}
              {data.applications.map((a) => (
                <tr key={a.application}>
                  <td>{a.application}</td>
                  <td>{a.requests}</td>
                  <td>{usd(a.monthly_increase_usd)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </div>
  );
}
