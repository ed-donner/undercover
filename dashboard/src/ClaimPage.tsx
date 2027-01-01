import {
  CustomerPanel,
  DecisionPanel,
  DocumentsPanel,
  ItemsPanel,
  PolicyPanel,
  StoryPanel,
} from "./ClaimPanels";
import { StateBadge } from "./StateBadge";
import { StepsPanel } from "./StepsPanel";
import type { Claim, Customer, Policy } from "./types";
import { useApi } from "./useApi";

export function ClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const url = `/api/claims/${claimId}`;
  const claim = useApi<Claim>(url, true);
  const policy = useApi<Policy>(`${url}/policy`, false);
  const customer = useApi<Customer>(`${url}/customer`, false);

  if (!claim.data) {
    return (
      <p className="muted">
        {claim.status === 404 ? "Claim not found" : "Loading the claim"}
      </p>
    );
  }
  return (
    <>
      <p>
        <a href="#/">Back to the queue</a>
      </p>
      <header className="claim-header">
        <h1 className="mono">{claim.data.claim_id}</h1>
        <StateBadge state={claim.data.state} />
      </header>
      <p className="lead">{claim.data.summary}</p>
      <div className="columns">
        <div className="column">
          <DecisionPanel claim={claim.data} onSignedOff={claim.reload} />
          <StepsPanel
            claimId={claimId}
            live={claim.data.state === "in_progress"}
          />
          <StoryPanel claim={claim.data} />
          <ItemsPanel claim={claim.data} />
          <DocumentsPanel claim={claim.data} />
        </div>
        <div className="column">
          {policy.data && <PolicyPanel policy={policy.data} />}
          {customer.data && <CustomerPanel customer={customer.data} />}
        </div>
      </div>
    </>
  );
}
