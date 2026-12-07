import { fetchClaims } from "./api";
import { DecisionBadge, StatusBadge } from "./Badges";
import { STATUS_LABELS, STATUSES, date, dollars, humanize } from "./format";
import { Link } from "./Link";
import { POLL_MS, useApi } from "./useApi";

export function QueuePage() {
  const { data: claims, error } = useApi(fetchClaims, POLL_MS);

  if (!claims) {
    return error ? (
      <p className="alert" role="alert">
        The queue can't be loaded: {error}
      </p>
    ) : (
      <p className="muted">Loading the queue</p>
    );
  }

  return (
    <>
      <h1>Claims queue</h1>
      <ul className="counts" aria-label="Claims by status">
        {STATUSES.map((status) => (
          <li className="count" key={status}>
            <span className="count-label">
              <span className={`dot status-${status}`} />
              {STATUS_LABELS[status]}
            </span>{" "}
            <span className="count-number">
              {claims.filter((c) => c.status === status).length}
            </span>
          </li>
        ))}
      </ul>
      <div className="panel table-panel">
        <table>
          <thead>
            <tr>
              <th>Claim</th>
              <th>Customer</th>
              <th>Type</th>
              <th>Summary</th>
              <th>Submitted</th>
              <th className="num">Claimed</th>
              <th>Status</th>
              <th>Decision</th>
              <th className="num">Payout</th>
            </tr>
          </thead>
          <tbody>
            {claims.map((claim) => (
              <tr key={claim.claim_id}>
                <td className="mono">
                  <Link to={`/claims/${claim.claim_id}`}>{claim.claim_id}</Link>
                </td>
                <td>{claim.customer_name}</td>
                <td>{humanize(claim.claim_type)}</td>
                <td className="wrap">{claim.summary}</td>
                <td>{date(claim.submitted_on)}</td>
                <td className="num mono">{dollars(claim.amount_claimed)}</td>
                <td>
                  <StatusBadge status={claim.status} />
                </td>
                <td>
                  {claim.decision && (
                    <DecisionBadge decision={claim.decision} />
                  )}
                </td>
                <td className="num mono">
                  {claim.payout === null ? "" : dollars(claim.payout)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
