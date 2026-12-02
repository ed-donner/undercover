import { loadQueue } from "./api";
import type { ClaimSummary, Status } from "./api";
import { money, outcomeLabels, statusLabels } from "./display";
import { useResource } from "./useResource";

const statuses = Object.keys(statusLabels) as Status[];

function QueueTable({ claims }: Readonly<{ claims: ClaimSummary[] }>) {
  return (
    <div className="panel table-scroll">
      <table className="queue-table">
        <thead>
          <tr>
            <th scope="col">Claim</th>
            <th scope="col">Summary</th>
            <th scope="col">Status</th>
            <th scope="col" className="amount">
              Amount claimed
            </th>
          </tr>
        </thead>
        <tbody>
          {claims.map((claim) => (
            <tr key={claim.claim_id}>
              <th scope="row">
                <a className="identifier" href={`#/claims/${claim.claim_id}`}>
                  {claim.claim_id}
                </a>
              </th>
              <td>{claim.summary}</td>
              <td>
                {claim.status === "decided" && claim.outcome ? (
                  <span className={`badge ${claim.outcome}`}>
                    {outcomeLabels[claim.outcome]}
                  </span>
                ) : (
                  <span className={`badge ${claim.status}`}>
                    {statusLabels[claim.status]}
                  </span>
                )}
              </td>
              <td className="amount">{money(claim.amount_claimed_cents)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Queue() {
  const { value: claims, error } = useResource(loadQueue, 1000);
  return (
    <>
      <header className="page-heading">
        <h1>Claims queue</h1>
        <p>Review claims and follow the UnderCover Agent’s progress.</p>
      </header>
      {error && (
        <p className="notice" role="alert">
          Could not load the queue. {error}
        </p>
      )}
      {!claims && !error && <p role="status">Loading claims…</p>}
      {claims && (
        <>
          <dl className="queue-counts" aria-label="Claims by status">
            {statuses.map((status) => (
              <div className="panel count" key={status}>
                <dt>
                  <span className={`status-dot ${status}`} />
                  {statusLabels[status]}
                </dt>
                <dd>
                  {claims.filter((claim) => claim.status === status).length}
                </dd>
              </div>
            ))}
          </dl>
          {claims.length > 0 ? (
            <QueueTable claims={claims} />
          ) : (
            <p>No claims in the queue.</p>
          )}
        </>
      )}
    </>
  );
}
