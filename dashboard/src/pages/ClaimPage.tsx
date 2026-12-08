import { useCallback } from "react";
import { Link, useParams } from "react-router";
import {
  getJson,
  loadHandlers,
  type Claim,
  type Customer,
  type Policy,
  type Step,
} from "../api";
import { ClaimStory, HistoryPanel, PolicyPanel } from "../claim/ClaimDetails";
import { DecisionPanel } from "../claim/DecisionPanel";
import { ReadPanel, StepsPanel } from "../claim/StepsPanel";
import { StatusBadge } from "../StatusBadge";
import { usePolling } from "../usePolling";

function PolicyAndHistory({ claim }: Readonly<{ claim: Claim }>) {
  const { data: policy } = usePolling(
    useCallback(
      () => getJson<Policy>(`/api/policies/${claim.policy_id}`),
      [claim.policy_id],
    ),
  );
  const { data: customer } = usePolling(
    useCallback(
      () => getJson<Customer>(`/api/customers/${claim.customer_id}`),
      [claim.customer_id],
    ),
  );
  return (
    <>
      {policy && <PolicyPanel policy={policy} />}
      {customer && <HistoryPanel customer={customer} />}
    </>
  );
}

export function ClaimPage() {
  const { claimId = "" } = useParams();
  const { data: claim, refresh } = usePolling(
    useCallback(() => getJson<Claim>(`/api/claims/${claimId}`), [claimId]),
  );
  const { data: steps } = usePolling(
    useCallback(
      () => getJson<Step[]>(`/api/claims/${claimId}/steps`),
      [claimId],
    ),
  );
  const { data: handlers } = usePolling(loadHandlers);
  if (!claim) return <p>Loading the claim</p>;
  return (
    <>
      <p>
        <Link to="/">Back to the queue</Link>
      </p>
      <h1>
        <span className="mono">{claim.claim_id}</span> {claim.customer_name}{" "}
        <StatusBadge status={claim.status} />
      </h1>
      <p className="note">{claim.summary}</p>
      <div className="claim-layout">
        <div>
          <DecisionPanel
            claim={claim}
            handlers={handlers ?? []}
            onSignedOff={refresh}
          />
          <ReadPanel steps={steps ?? []} />
          <StepsPanel steps={steps ?? []} />
          <PolicyAndHistory claim={claim} />
        </div>
        <div>
          <ClaimStory claim={claim} />
        </div>
      </div>
    </>
  );
}
