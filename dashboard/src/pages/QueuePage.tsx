import { Link } from "react-router";
import {
  loadClaims,
  loadLatestRun,
  type ClaimSummary,
  type Status,
} from "../api";
import { money, sentenceCase, statusLabels } from "../format";
import { RunPanel } from "../run/RunPanel";
import { StatusBadge } from "../StatusBadge";
import { usePolling } from "../usePolling";

const STATUSES: Status[] = [
  "waiting",
  "in_progress",
  "awaiting_signoff",
  "decided",
];

function StateCounts({ claims }: Readonly<{ claims: ClaimSummary[] }>) {
  return (
    <ul className="counts" aria-label="Claims by state">
      {STATUSES.map((status) => (
        <li key={status} className={`count count-${status}`}>
          <span className="count-number">
            {claims.filter((claim) => claim.status === status).length}
          </span>
          <span>{statusLabels[status]}</span>
        </li>
      ))}
    </ul>
  );
}

function ClaimRow({ claim }: Readonly<{ claim: ClaimSummary }>) {
  return (
    <tr>
      <td className="mono">
        <Link to={`/claims/${claim.claim_id}`}>{claim.claim_id}</Link>
      </td>
      <td>{claim.customer_name}</td>
      <td>{sentenceCase(claim.claim_type)}</td>
      <td>{claim.summary}</td>
      <td className="mono number">{money(claim.amount_claimed)}</td>
      <td className="mono">{claim.submitted_on}</td>
      <td>
        <StatusBadge status={claim.status} />
      </td>
      <td>{claim.decision ? sentenceCase(claim.decision) : ""}</td>
      <td className="mono number">
        {claim.payout === null ? "" : money(claim.payout)}
      </td>
    </tr>
  );
}

export function QueuePage() {
  const { data: claims } = usePolling(loadClaims);
  const { data: run } = usePolling(loadLatestRun);
  if (!claims) return <p>Loading the queue</p>;
  return (
    <>
      <h1>Claims queue</h1>
      <StateCounts claims={claims} />
      <RunPanel run={run} />
      <section className="panel">
        <table>
          <thead>
            <tr>
              <th>Claim</th>
              <th>Customer</th>
              <th>Type</th>
              <th>Summary</th>
              <th className="number">Claimed</th>
              <th>Submitted</th>
              <th>State</th>
              <th>Decision</th>
              <th className="number">Payout</th>
            </tr>
          </thead>
          <tbody>
            {claims.map((claim) => (
              <ClaimRow key={claim.claim_id} claim={claim} />
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
