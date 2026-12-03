import { useCallback } from "react";
import {
  getClaim,
  getCustomerHistory,
  getPolicy,
  listSteps,
  type Claim,
  type CustomerHistory,
  type Policy,
  type Step,
} from "./api";
import { StatusBadge } from "./Badges";
import {
  DecisionPanel,
  DocumentsPanel,
  HistoryPanel,
  ItemsPanel,
  PolicyPanel,
  StepsPanel,
} from "./ClaimPanels";
import { humanize, money } from "./format";
import { usePolling } from "./usePolling";

interface ClaimView {
  claim: Claim;
  steps: Step[];
  policy: Policy;
  history: CustomerHistory;
}

async function loadClaimView(claimId: string): Promise<ClaimView> {
  const claim = await getClaim(claimId);
  const [steps, policy, history] = await Promise.all([
    listSteps(claimId),
    getPolicy(claim.policy_id),
    getCustomerHistory(claim.customer_id),
  ]);
  return { claim, steps, policy, history };
}

const pace = (view?: ClaimView) =>
  view?.claim.status === "in_progress" ? 1000 : 3000;

export function ClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const load = useCallback(() => loadClaimView(claimId), [claimId]);
  const { data, failed, reload } = usePolling(load, pace);

  if (!data) {
    return (
      <p className="muted">
        {failed ? "Could not load this claim." : "Loading the claim"}
      </p>
    );
  }

  const { claim, steps, policy, history } = data;
  return (
    <>
      <a className="back" href="#/">
        Back to the queue
      </a>
      <header className="page-header">
        <div className="claim-title">
          <span className="mono">{claim.claim_id}</span>
          <StatusBadge status={claim.status} />
        </div>
        <h1>{claim.summary}</h1>
        <dl className="facts">
          <div>
            <dt>Type</dt>
            <dd>{humanize(claim.claim_type)}</dd>
          </div>
          <div>
            <dt>Incident</dt>
            <dd>
              {claim.incident_date}, {claim.incident_location}
            </dd>
          </div>
          <div>
            <dt>Submitted</dt>
            <dd>{claim.submitted_on}</dd>
          </div>
          <div>
            <dt>Claimed</dt>
            <dd className="mono">{money(claim.amount_claimed)}</dd>
          </div>
        </dl>
      </header>

      <div className="claim-grid">
        <div className="column">
          <section className="panel" aria-labelledby="story">
            <h2 id="story">The customer's story</h2>
            <blockquote className="story">{claim.story}</blockquote>
          </section>
          <ItemsPanel claim={claim} />
          <DocumentsPanel claim={claim} />
          <StepsPanel steps={steps} />
        </div>
        <div className="column">
          <DecisionPanel claim={claim} onSignedOff={reload} />
          <PolicyPanel policy={policy} />
          <HistoryPanel history={history} />
        </div>
      </div>
    </>
  );
}
