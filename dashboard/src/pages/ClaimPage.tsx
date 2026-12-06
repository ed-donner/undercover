import { useCallback } from "react";
import { Link, useParams } from "react-router";
import { api, ApiError } from "../api";
import {
  ClaimFacts,
  Documents,
  HistoryPanel,
  Items,
  PolicyPanel,
} from "../components/ClaimPanels";
import { DecisionPanel } from "../components/DecisionPanel";
import { StatusBadge } from "../components/StatusBadge";
import { usePolling } from "../usePolling";

export function ClaimPage() {
  const { claimId = "" } = useParams();
  const load = useCallback(() => api.claim(claimId), [claimId]);
  const { data: detail, error } = usePolling(load, null);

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
          <PolicyPanel detail={detail} />
          <HistoryPanel detail={detail} />
        </div>
      </div>
    </>
  );
}
