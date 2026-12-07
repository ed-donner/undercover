import { useCallback } from "react";
import { type Claim, fetchClaim } from "./api";
import { StatusBadge } from "./Badges";
import { DecisionPanel } from "./DecisionPanel";
import { date, dollars, humanize } from "./format";
import { Link } from "./Link";
import { HistoryPanel, PolicyPanel } from "./RecordPanels";
import { StepsPanel } from "./StepsPanel";
import { POLL_MS, useApi } from "./useApi";

function ClaimPanel({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel" aria-labelledby="the-claim">
      <h2 id="the-claim">The claim</h2>
      <dl className="facts">
        <dt>Type</dt>
        <dd>{humanize(claim.claim_type)}</dd>
        <dt>Incident</dt>
        <dd>
          {date(claim.incident_date)}, {claim.incident_location}
        </dd>
        <dt>Submitted</dt>
        <dd>{date(claim.submitted_on)}</dd>
      </dl>
      <h3>The customer's story</h3>
      <p className="story">{claim.story}</p>
      <h3>Items claimed</h3>
      <table>
        <thead>
          <tr>
            <th>Item</th>
            <th>Category</th>
            <th className="num">Amount</th>
          </tr>
        </thead>
        <tbody>
          {claim.items.map((item) => (
            <tr key={item.description}>
              <td className="wrap">{item.description}</td>
              <td>{humanize(item.category)}</td>
              <td className="num mono">{dollars(item.amount)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <th colSpan={2}>Total</th>
            <td className="num mono">{dollars(claim.amount_claimed)}</td>
          </tr>
        </tfoot>
      </table>
      <h3>Documents</h3>
      <ul className="documents">
        {claim.documents.map((document) => (
          <li key={document.name}>
            <strong>{document.name}</strong>{" "}
            <span className="muted">({humanize(document.type)})</span>
            <p>{document.content}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function ClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const loadClaim = useCallback(() => fetchClaim(claimId), [claimId]);
  const { data: claim, error, reload } = useApi(loadClaim, POLL_MS);

  if (!claim) {
    return error ? (
      <>
        <p className="alert" role="alert">
          {error}
        </p>
        <Link to="/">Back to the queue</Link>
      </>
    ) : (
      <p className="muted">Loading {claimId}</p>
    );
  }

  return (
    <>
      <Link to="/">Back to the queue</Link>
      <div className="claim-heading">
        <h1>
          <span className="mono">{claim.claim_id}</span> {claim.summary}
        </h1>
        <StatusBadge status={claim.status} />
      </div>
      <div className="claim-grid">
        <div>
          <ClaimPanel claim={claim} />
          <StepsPanel claimId={claim.claim_id} />
        </div>
        <div>
          <DecisionPanel claim={claim} onChange={reload} />
          <PolicyPanel policyId={claim.policy_id} />
          <HistoryPanel customerId={claim.customer_id} />
        </div>
      </div>
    </>
  );
}
