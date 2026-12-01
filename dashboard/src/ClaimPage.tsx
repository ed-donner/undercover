import { useCallback, useState } from "react";
import { Activity } from "./Activity";
import { api } from "./api";
import type { Claim } from "./api";
import { CustomerPanel, PolicyPanel } from "./Records";
import { DecisionPanel } from "./DecisionPanel";
import { SectionsRead } from "./SectionsRead";
import { errorMessage, formatDate, formatMoney, humanize } from "./format";
import { StatusBadge } from "./StatusBadge";
import { usePoll } from "./usePoll";

const REFRESH_MS = 1000;

function RunButton({
  claimId,
  onStarted,
}: Readonly<{ claimId: string; onStarted: () => void }>) {
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string>();

  const start = () => {
    setStarting(true);
    setError(undefined);
    api
      .runAgent(claimId)
      .then(onStarted)
      .catch((reason: unknown) => {
        setError(errorMessage(reason));
        setStarting(false);
      });
  };

  return (
    <div>
      <button type="button" onClick={start} disabled={starting}>
        {starting ? "Starting the agent" : "Run agent"}
      </button>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

function ClaimDetails({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <>
      <section className="panel">
        <h2>What happened</h2>
        <p className="story">{claim.story}</p>
        <dl className="facts">
          <dt>Type</dt>
          <dd>{humanize(claim.claim_type)}</dd>
          <dt>Incident</dt>
          <dd>
            {formatDate(claim.incident_date)}, {claim.incident_location}
          </dd>
          <dt>Submitted</dt>
          <dd>{formatDate(claim.submitted_on)}</dd>
        </dl>
      </section>
      <section className="panel">
        <h2>Items claimed</h2>
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Item</th>
              <th scope="col">Category</th>
              <th scope="col">Goods type</th>
              <th scope="col" className="number">
                Amount
              </th>
            </tr>
          </thead>
          <tbody>
            {claim.items.map((item) => (
              <tr key={item.description}>
                <td>{item.description}</td>
                <td>{humanize(item.category)}</td>
                <td className="mono">{item.goods_types.join(", ")}</td>
                <td className="number mono">{formatMoney(item.amount)}</td>
              </tr>
            ))}
            <tr>
              <td className="total">Total claimed</td>
              <td />
              <td />
              <td className="number mono total">
                {formatMoney(claim.amount_claimed)}
              </td>
            </tr>
          </tbody>
        </table>
      </section>
      <section className="panel">
        <h2>Documents</h2>
        {claim.documents.map((document) => (
          <article key={document.name} className="document">
            <h3>{document.name}</h3>
            <p className="muted">{humanize(document.type)}</p>
            <p>{document.content}</p>
          </article>
        ))}
      </section>
    </>
  );
}

export function ClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const loadClaim = useCallback(() => api.getClaim(claimId), [claimId]);
  const [claim, refresh] = usePoll(loadClaim, REFRESH_MS);

  if (!claim) return <p className="muted">Loading {claimId}</p>;

  return (
    <>
      <a className="back" href="#/">
        Back to the queue
      </a>
      <div className="claim-header">
        <div>
          <div className="claim-title">
            <h1 className="mono">{claim.claim_id}</h1>
            <StatusBadge status={claim.status} />
          </div>
          <p className="muted">{claim.summary}</p>
          {claim.failures > 0 && (
            <p className="error">
              The agent has failed on this claim{" "}
              {claim.failures === 1
                ? "once"
                : `${String(claim.failures)} times`}
              .
            </p>
          )}
        </div>
        {claim.status === "waiting" && (
          <RunButton claimId={claim.claim_id} onStarted={refresh} />
        )}
      </div>
      <div className="columns">
        <div>
          <ClaimDetails claim={claim} />
        </div>
        <div>
          <DecisionPanel claim={claim} onSignedOff={refresh} />
          <SectionsRead claim={claim} />
          <Activity claimId={claim.claim_id} />
          <PolicyPanel policyId={claim.policy_id} />
          <CustomerPanel customerId={claim.customer_id} />
        </div>
      </div>
    </>
  );
}
