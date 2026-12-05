import { listClaims } from "./api";
import { DecisionBadge, StatusBadge } from "./Badges";
import { humanize, money, statuses, statusLabels } from "./format";
import { usePolling } from "./usePolling";

export function QueuePage() {
  const { data: claims, failed } = usePolling(listClaims, 3000);

  if (!claims) {
    return (
      <p className="muted">
        {failed ? "Could not load the queue." : "Loading the queue"}
      </p>
    );
  }

  return (
    <>
      <header className="page-header">
        <h1>Claims queue</h1>
        <p className="muted">
          The UnderCover Agent works these claims in order.
        </p>
      </header>

      <dl className="counts" aria-label="Claims by status">
        {statuses.map((status) => (
          <div className={`panel count count-${status}`} key={status}>
            <dt>{statusLabels[status]}</dt>
            <dd>{claims.filter((claim) => claim.status === status).length}</dd>
          </div>
        ))}
      </dl>

      <div className="panel table-panel">
        <table className="queue">
          <thead>
            <tr>
              <th scope="col">Claim</th>
              <th scope="col">Type</th>
              <th scope="col">Summary</th>
              <th scope="col" className="number">
                Claimed
              </th>
              <th scope="col">Status</th>
              <th scope="col">Decision</th>
              <th scope="col" className="number">
                Payout
              </th>
            </tr>
          </thead>
          <tbody>
            {claims.map((claim) => (
              <tr key={claim.claim_id}>
                <td>
                  <a
                    className="row-link mono"
                    href={`#/claims/${claim.claim_id}`}
                  >
                    {claim.claim_id}
                  </a>
                </td>
                <td>{humanize(claim.claim_type)}</td>
                <td>{claim.summary}</td>
                <td className="number mono">{money(claim.amount_claimed)}</td>
                <td>
                  <StatusBadge status={claim.status} />
                </td>
                <td>
                  {claim.decision ? (
                    <DecisionBadge decision={claim.decision} />
                  ) : (
                    <span className="muted">None yet</span>
                  )}
                </td>
                <td className="number mono">
                  {claim.payout === null ? "" : money(claim.payout)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
