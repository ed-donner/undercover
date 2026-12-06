import { useCallback } from "react";
import { Link, useParams } from "react-router";
import { api, ApiError, type ClaimDetail } from "../api";
import {
  ClaimFacts,
  Documents,
  HistoryPanel,
  Items,
  PolicyPanel,
} from "../components/ClaimPanels";
import { DecisionPanel } from "../components/DecisionPanel";
import { SignOffForm } from "../components/SignOffForm";
import { StatusBadge } from "../components/StatusBadge";
import { StepList } from "../components/StepList";
import { usePolling } from "../usePolling";

export const CLAIM_REFRESH_MS = 2000;

/** Refresh until the claim is settled and the agent has given its final reply. */
function whileOpen(detail: ClaimDetail | null): number | null {
  if (!detail) return CLAIM_REFRESH_MS;
  const settled = ["awaiting_sign_off", "decided"].includes(
    detail.claim.status,
  );
  const last = detail.steps.at(-1);
  const finished = last === undefined || last.kind === "message";
  return settled && finished ? null : CLAIM_REFRESH_MS;
}

export function ClaimPage() {
  const { claimId = "" } = useParams();
  const load = useCallback(() => api.claim(claimId), [claimId]);
  const { data: detail, error, reload } = usePolling(load, whileOpen);

  if (error instanceof ApiError && error.status === 404) {
    return (
      <>
        <h1>Claim not found</h1>
        <p>
          There is no claim <span className="mono">{claimId}</span>.{" "}
          <Link to="/">Back to the queue</Link>
        </p>
      </>
    );
  }
  if (error) return <p className="message">The claim could not be loaded.</p>;
  if (!detail) return <p className="message">Loading the claim…</p>;

  return (
    <>
      <p className="crumb">
        <Link to="/">Claims queue</Link>
      </p>
      <div className="title-line">
        <h1 className="mono">{detail.claim.claim_id}</h1>
        <StatusBadge status={detail.claim.status} />
      </div>
      <p className="lede">{detail.claim.summary}</p>
      <div className="columns">
        <div className="column">
          <ClaimFacts detail={detail} />
          <Items detail={detail} />
          <Documents detail={detail} />
        </div>
        <div className="column">
          <DecisionPanel detail={detail} />
          {detail.claim.status === "awaiting_sign_off" && detail.decision && (
            <section className="panel" aria-label="Sign-off">
              <SignOffForm
                claimId={detail.claim.claim_id}
                payout={detail.decision.payout}
                onSignedOff={reload}
              />
            </section>
          )}
          <StepList steps={detail.steps} />
          <PolicyPanel detail={detail} />
          <HistoryPanel detail={detail} />
        </div>
      </div>
    </>
  );
}
