import { type ClaimSummary, useApi } from "./api";
import {
  DECISION_LABELS,
  STATUSES,
  STATUS_LABELS,
  date,
  money,
  words,
} from "./format";
import { StatusPill } from "./StatusPill";

export function Queue() {
  const { data: claims, error } = useApi<ClaimSummary[]>("/api/claims", 3000);

  if (!claims) {
    return error ? (
      <p role="alert">Couldn't load the queue: {error}</p>
    ) : (
      <p>Loading the queue</p>
    );
  }

  return (
    <>
      <h1>Claims queue</h1>
      <section className="tiles" aria-label="Claims by status">
        {STATUSES.map((status) => (
          <div key={status} className={`tile tile-${status}`}>
            <span className="tile-count">
              {claims.filter((claim) => claim.status === status).length}
            </span>
            <span>{STATUS_LABELS[status]}</span>
          </div>
        ))}
      </section>
      <section className="panel">
        <table className="queue">
          <thead>
            <tr>
              <th>Claim</th>
              <th>Type</th>
              <th>Customer</th>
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
                <td>
                  <a className="mono" href={`#/claims/${claim.claim_id}`}>
                    {claim.claim_id}
                  </a>
                  <div className="muted">{claim.summary}</div>
                </td>
                <td>{words(claim.claim_type)}</td>
                <td>{claim.customer_name}</td>
                <td className="nowrap">{date(claim.submitted_on)}</td>
                <td className="num mono">{money(claim.amount_claimed)}</td>
                <td>
                  <StatusPill status={claim.status} />
                </td>
                <td>{claim.decision ? DECISION_LABELS[claim.decision] : ""}</td>
                <td className="num mono">
                  {claim.payout === null ? "" : money(claim.payout)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
