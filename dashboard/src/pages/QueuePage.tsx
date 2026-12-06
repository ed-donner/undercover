import { Link } from "react-router";
import { api } from "../api";
import { StatusBadge } from "../components/StatusBadge";
import { date, money, statusLabels, statusOrder, words } from "../format";
import { usePolling } from "../usePolling";

export const QUEUE_REFRESH_MS = 3000;
const always = () => QUEUE_REFRESH_MS;

export function QueuePage() {
  const { data: claims, error } = usePolling(api.claims, always);

  if (error) return <p className="message">The queue could not be loaded.</p>;
  if (!claims) return <p className="message">Loading the queue…</p>;

  return (
    <>
      <h1>Claims queue</h1>
      <ul className="counts" aria-label="Claims by status">
        {statusOrder.map((status) => (
          <li key={status} className={`count status-${status}`}>
            <span className="number">
              {claims.filter((c) => c.status === status).length}
            </span>
            <span>{statusLabels[status]}</span>
          </li>
        ))}
      </ul>
      <section className="panel">
        <table className="queue">
          <thead>
            <tr>
              <th scope="col">Claim</th>
              <th scope="col">Customer</th>
              <th scope="col">Type</th>
              <th scope="col">Summary</th>
              <th scope="col" className="amount">
                Claimed
              </th>
              <th scope="col">Submitted</th>
              <th scope="col">Status</th>
            </tr>
          </thead>
          <tbody>
            {claims.map((claim) => (
              <tr key={claim.claim_id}>
                <td>
                  <Link className="mono" to={`/claims/${claim.claim_id}`}>
                    {claim.claim_id}
                  </Link>
                </td>
                <td>{claim.customer_name}</td>
                <td>{words(claim.claim_type)}</td>
                <td>{claim.summary}</td>
                <td className="amount mono">{money(claim.amount_claimed)}</td>
                <td>{date(claim.submitted_on)}</td>
                <td>
                  <StatusBadge status={claim.status} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
