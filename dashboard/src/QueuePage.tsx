import {
  date,
  money,
  STATE_LABELS,
  STATES,
  VERDICT_LABELS,
  words,
} from "./format";
import { StateBadge } from "./StateBadge";
import type { ClaimSummary } from "./types";
import { useApi } from "./useApi";

function decisionText(claim: ClaimSummary): string {
  if (claim.decision === null) return "";
  const label = VERDICT_LABELS[claim.decision];
  return claim.decision === "approve" && claim.payout !== null
    ? `${label} ${money(claim.payout)}`
    : label;
}

export function QueuePage() {
  const { data: claims, status } = useApi<ClaimSummary[]>("/api/claims", true);
  if (!claims) {
    return (
      <p className="muted">
        {status === undefined
          ? "Loading the queue"
          : "The queue could not be loaded"}
      </p>
    );
  }
  return (
    <>
      <h1>Claims queue</h1>
      <section className="tiles" aria-label="Claims by state">
        {STATES.map((state) => (
          <div key={state} className={`tile tile-${state}`}>
            <span className="tile-count">
              {claims.filter((c) => c.state === state).length}
            </span>
            <span className="tile-label">{STATE_LABELS[state]}</span>
          </div>
        ))}
      </section>
      <section className="panel">
        <table>
          <thead>
            <tr>
              <th>Claim</th>
              <th>Summary</th>
              <th>Type</th>
              <th>Submitted</th>
              <th className="number">Claimed</th>
              <th>State</th>
              <th>Decision</th>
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
                <td>{claim.summary}</td>
                <td>{words(claim.claim_type)}</td>
                <td className="mono">{date(claim.submitted_on)}</td>
                <td className="number">{money(claim.amount_claimed)}</td>
                <td>
                  <StateBadge state={claim.state} />
                </td>
                <td className="mono">{decisionText(claim)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
