import { useState } from "react";
import { ApiError, request } from "./api";
import type { Claim, ProcessAccepted } from "./types";

export function ProcessClaim({
  claim,
  onUpdate,
}: Readonly<{
  claim: Claim;
  onUpdate: (claim: Claim) => void;
}>) {
  const [phase, setPhase] = useState<
    "idle" | "posting" | "checking" | "unconfirmed"
  >("idle");
  const [error, setError] = useState("");

  async function checkStatus() {
    setPhase("checking");
    try {
      const current = await request<Claim>(`/claims/${claim.claim_id}`);
      onUpdate(current);
      setPhase("idle");
    } catch {
      setPhase("unconfirmed");
    }
  }

  async function submit() {
    if (phase === "unconfirmed") {
      setError("");
      await checkStatus();
      return;
    }
    if (phase !== "idle") return;
    setPhase("posting");
    setError("");
    try {
      const accepted = await request<ProcessAccepted>(
        `/claims/${claim.claim_id}/process`,
        undefined,
        "POST",
      );
      onUpdate({
        ...claim,
        state: accepted.state,
        thread_id: accepted.thread_id,
      });
      setPhase("idle");
    } catch (failure) {
      const status =
        failure instanceof ApiError ? ` (HTTP ${String(failure.status)})` : "";
      setError(`The processing request failed${status}.`);
      await checkStatus();
    }
  }

  if (claim.state !== "waiting") return null;
  const busy = phase === "posting" || phase === "checking";
  const label = phase === "unconfirmed" ? "Check status" : "Process claim";
  let actionText = label;
  if (phase === "posting") actionText = "Starting…";
  if (phase === "checking") actionText = "Checking…";
  return (
    <div
      className="process-action"
      role="group"
      aria-label={`Processing ${claim.claim_id}`}
    >
      {error && <p role="alert">{error}</p>}
      {phase === "unconfirmed" && (
        <p role="alert">
          Could not confirm whether processing started. Check status before
          trying again.
        </p>
      )}
      <button
        className="primary"
        disabled={busy}
        aria-label={`${label} ${claim.claim_id}`}
        onClick={() => {
          void submit();
        }}
      >
        {actionText}
      </button>
    </div>
  );
}
