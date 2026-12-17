import { Link } from "react-router";
import { listClaims, type Status } from "./api";
import { OUTCOME_LABELS, STATUS_LABELS, date, label, money } from "./format";
import { StatusBadge } from "./StatusBadge";
import { usePolling } from "./usePolling";

const STATUSES: Status[] = [
  "waiting",
  "in_progress",
  "awaiting_sign_off",
  "decided",
];

export function QueuePage() {
  const { data: queue, error } = usePolling(listClaims, 3000);

  return (
    <>
      <div className="page-title">
        <h1>Claims queue</h1>
      </div>
      {error && <p className="error">The backend isn't responding: {error}</p>}
      {!queue && !error && <p className="muted">Loading the queue</p>}
      {queue && (
        <>
          <section className="counts" aria-label="Claims by status">
            {STATUSES.map((status) => (
              <div className="count" key={status}>
                <StatusBadge status={status} />
                <span
                  className="count-number"
                  aria-label={`${STATUS_LABELS[status]}: count`}
                >
                  {queue.filter((claim) => claim.status === status).length}
                </span>
              </div>
            ))}
          </section>
          <section className="panel">
            <table>
              <thead>
                <tr>
                  <th>Claim</th>
                  <th>Claimant</th>
                  <th>Type</th>
                  <th>Summary</th>
                  <th>Submitted</th>
                  <th className="number">Claimed</th>
                  <th>Status</th>
                  <th>Decision</th>
                </tr>
              </thead>
              <tbody>
                {queue.map((claim) => (
                  <tr key={claim.claim_id}>
                    <td className="mono">
                      <Link to={`/claims/${claim.claim_id}`}>
                        {claim.claim_id}
                      </Link>
                    </td>
                    <td>{claim.claimant}</td>
                    <td>{label(claim.claim_type)}</td>
                    <td>{claim.summary}</td>
                    <td className="nowrap">{date(claim.submitted_on)}</td>
                    <td className="number">{money(claim.amount_claimed)}</td>
                    <td>
                      <StatusBadge status={claim.status} />
                    </td>
                    <td>
                      {claim.decision && OUTCOME_LABELS[claim.decision]}
                      {claim.decision === "approve" &&
                        claim.payout !== null && (
                          <span className="mono"> {money(claim.payout)}</span>
                        )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        </>
      )}
    </>
  );
}
