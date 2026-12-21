import { listClaims, type Status } from "./api";
import { DecisionChip, StatusChip } from "./Chips";
import { label, money, STATUSES } from "./format";
import { usePolling } from "./usePolling";

export function QueuePage() {
  const { data: claims, error } = usePolling(listClaims);

  if (error) {
    return (
      <p role="alert" className="alert">
        The queue could not be loaded. {error}
      </p>
    );
  }
  if (!claims) return <p>Loading the queue…</p>;

  const statuses = Object.keys(STATUSES) as Status[];
  return (
    <>
      <h1>Claims queue</h1>
      <ul className="counts" aria-label="Claims by status">
        {statuses.map((status) => (
          <li key={status} className="panel">
            <StatusChip status={status} />
            <span className="number">
              {claims.filter((claim) => claim.status === status).length}
            </span>
          </li>
        ))}
      </ul>
      <section className="panel">
        <table>
          <thead>
            <tr>
              <th>Claim</th>
              <th>Customer</th>
              <th>Type</th>
              <th>Summary</th>
              <th className="amount">Claimed</th>
              <th>Status</th>
              <th>Decision</th>
              <th className="amount">Payout</th>
            </tr>
          </thead>
          <tbody>
            {claims.map((claim) => (
              <tr key={claim.claim_id}>
                <td>
                  <a className="mono" href={`#/claims/${claim.claim_id}`}>
                    {claim.claim_id}
                  </a>
                </td>
                <td>{claim.customer_name}</td>
                <td>{label(claim.claim_type)}</td>
                <td>{claim.summary}</td>
                <td className="amount number">{money(claim.amount_claimed)}</td>
                <td>
                  <StatusChip status={claim.status} />
                </td>
                <td>
                  {claim.decision && <DecisionChip decision={claim.decision} />}
                </td>
                <td className="amount number">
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
