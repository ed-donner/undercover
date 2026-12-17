import { useCallback } from "react";
import { Link, useParams } from "react-router";
import { getClaim, getClaimHistory, getPolicy, listSteps } from "./api";
import { ClaimDetails, HistoryPanel, PolicyPanel } from "./ClaimPanels";
import { DecisionPanel } from "./DecisionPanel";
import { StatusBadge } from "./StatusBadge";
import { StepsPanel } from "./StepsPanel";
import { usePolling } from "./usePolling";

export function ClaimPage() {
  const { claimId = "" } = useParams();

  const loadClaim = useCallback(
    () => Promise.all([getClaim(claimId), listSteps(claimId)]),
    [claimId],
  );
  const loadRecords = useCallback(async () => {
    const claim = await getClaim(claimId);
    const [policy, history] = await Promise.all([
      getPolicy(claim.policy_id),
      getClaimHistory(claim.customer_id),
    ]);
    return { policy, history };
  }, [claimId]);

  const live = usePolling(loadClaim, 2000);
  const records = usePolling(loadRecords, null);
  const error = live.error ?? records.error;

  if (!live.data) {
    return (
      <>
        <Link to="/">Back to the queue</Link>
        {error ? (
          <p className="error">{error}</p>
        ) : (
          <p className="muted">Loading {claimId}</p>
        )}
      </>
    );
  }

  const [claim, steps] = live.data;
  return (
    <>
      <Link to="/">Back to the queue</Link>
      <div className="page-title">
        <h1 className="mono">{claim.claim_id}</h1>
        <StatusBadge status={claim.status} />
        <span className="muted">{claim.summary}</span>
      </div>
      {error && <p className="error">{error}</p>}
      <div className="claim-grid">
        <div>
          <ClaimDetails claim={claim} />
        </div>
        <div>
          <DecisionPanel claim={claim} onSignedOff={live.refresh} />
          {records.data && <PolicyPanel policy={records.data.policy} />}
          {records.data && <HistoryPanel history={records.data.history} />}
        </div>
      </div>
      <StepsPanel steps={steps} />
    </>
  );
}
