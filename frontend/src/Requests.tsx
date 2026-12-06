import { api } from "./api";
import { Badge, ErrorAlert, Loading, useLoad, usd } from "./ui";

export default function Requests({ onOpen }: { onOpen: (id: string) => void }) {
  const { data, error, loading } = useLoad(api.listRequests);
  if (loading) return <Loading what="requests" />;
  return (
    <div className="card">
      <h2>Requests</h2>
      <ErrorAlert message={error} />
      {data?.length === 0 && <p>No requests yet. Create one from “New request”.</p>}
      {data && data.length > 0 && (
        <table>
          <caption className="sr-only">Requests of your team</caption>
          <thead>
            <tr>
              <th>Request</th>
              <th>Application</th>
              <th>Module</th>
              <th>State</th>
              <th>Risk</th>
              <th>Est. monthly change (demo)</th>
              <th>Requester</th>
            </tr>
          </thead>
          <tbody>
            {data.map((r) => (
              <tr key={r.id}>
                <td>
                  <button className="link" onClick={() => onOpen(r.id)} aria-label={`Open request ${r.id.slice(0, 8)}`}>
                    {r.text.length > 60 ? `${r.text.slice(0, 60)}…` : r.text}
                  </button>
                </td>
                <td>{r.application}</td>
                <td>{r.module_id ?? "—"}</td>
                <td>
                  <Badge kind={r.state}>{r.state}</Badge>
                </td>
                <td>{r.risk ? <Badge kind={r.risk}>{r.risk}</Badge> : "—"}</td>
                <td>{usd(r.monthly_increase_usd)}</td>
                <td>{r.requester}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
