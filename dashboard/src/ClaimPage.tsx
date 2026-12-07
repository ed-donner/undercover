import { useCallback } from "react";
import { fetchClaim } from "./api";
import { StatusBadge } from "./Badges";
import { POLL_MS, useApi } from "./useApi";

export function ClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const loadClaim = useCallback(() => fetchClaim(claimId), [claimId]);
  const { data: claim, error } = useApi(loadClaim, POLL_MS);

  if (!claim) {
    return error ? (
      <p className="alert" role="alert">
        {error}
      </p>
    ) : (
      <p className="muted">Loading {claimId}</p>
    );
  }

  return (
    <>
      <h1>
        <span className="mono">{claim.claim_id}</span> {claim.summary}
      </h1>
      <StatusBadge status={claim.status} />
    </>
  );
}
