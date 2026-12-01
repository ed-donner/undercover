import { api } from "./api";
import {
  DECISION_LABELS,
  STATUS_LABELS,
  STATUSES,
  formatDate,
  formatMoney,
  humanize,
} from "./format";
import { ResetData } from "./ResetData";
import { RunPanel } from "./RunPanel";
import { StatusBadge } from "./StatusBadge";
import { usePoll } from "./usePoll";

const REFRESH_MS = 3000;

export function Queue() {
  const [claims, refresh] = usePoll(api.listClaims, REFRESH_MS);

  if (!claims) return <p className="muted">Loading the queue</p>;

  return (
    <>
      <div className="queue-header">
        <h1>Claims queue</h1>
        <ResetData onReset={refresh} />
      </div>
      <section className="counts" aria-label="Claims by state">
        {STATUSES.map((status) => (
          <div key={status} className={`count count-${status}`}>
            <span className="count-number">
              {claims.filter((c) => c.status === status).length}
            </span>
            <span>{STATUS_LABELS[status]}</span>
          </div>
        ))}
      </section>
      <RunPanel waiting={claims.filter((c) => c.status === "waiting").length} />
      <section className="panel">
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Claim</th>
              <th scope="col">Customer</th>
              <th scope="col">Type</th>
              <th scope="col">Summary</th>
              <th scope="col" className="number">
                Claimed
              </th>
              <th scope="col">Submitted</th>
              <th scope="col">State</th>
              <th scope="col">Decision</th>
              <th scope="col" className="number">
                Payout
              </th>
            </tr>
          </thead>
          <tbody>
            {claims.map((claim) => (
              <tr key={claim.claim_id}>
                <td className="nowrap">
                  <a className="mono" href={`#/claims/${claim.claim_id}`}>
                    {claim.claim_id}
                  </a>
                </td>
                <td>{claim.customer_name}</td>
                <td>{humanize(claim.claim_type)}</td>
                <td>{claim.summary}</td>
                <td className="number mono">
                  {formatMoney(claim.amount_claimed)}
                </td>
                <td className="nowrap">{formatDate(claim.submitted_on)}</td>
                <td>
                  <StatusBadge status={claim.status} />
                </td>
                <td>{claim.decision ? DECISION_LABELS[claim.decision] : ""}</td>
                <td className="number mono">
                  {claim.payout === null ? "" : formatMoney(claim.payout)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
