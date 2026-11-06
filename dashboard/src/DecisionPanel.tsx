import { useState } from "react";
import { api } from "./api";
import type { Claim } from "./api";
import {
  DECISION_LABELS,
  errorMessage,
  formatMoney,
  paymentStatus,
} from "./format";
import { usePoll } from "./usePoll";

function SignOff({
  claimId,
  payout,
  onSignedOff,
}: Readonly<{ claimId: string; payout: number; onSignedOff: () => void }>) {
  const [handlers] = usePoll(api.listHandlers, null);
  const [handlerId, setHandlerId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  const signOff = () => {
    setBusy(true);
    setError(undefined);
    api
      .signOff(claimId, handlerId)
      .then(onSignedOff)
      .catch((reason: unknown) => {
        setError(errorMessage(reason));
        setBusy(false);
      });
  };

  return (
    <div className="notice">
      <strong>Waiting for sign-off.</strong> The payout of {formatMoney(payout)}{" "}
      is over the approval limit, so the payment is held until a handler signs
      off.
      <div className="sign-off">
        <label>
          Handler{" "}
          <select
            value={handlerId}
            onChange={(event) => {
              setHandlerId(event.target.value);
            }}
          >
            <option value="">Choose a handler</option>
            {handlers
              ?.filter((handler) => handler.can_approve_over_limit)
              .map((handler) => (
                <option key={handler.handler_id} value={handler.handler_id}>
                  {handler.name}
                </option>
              ))}
          </select>
        </label>
        <button
          type="button"
          onClick={signOff}
          disabled={busy || handlerId === ""}
        >
          Sign off and pay {formatMoney(payout)}
        </button>
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

export function DecisionPanel({
  claim,
  onSignedOff,
}: Readonly<{ claim: Claim; onSignedOff: () => void }>) {
  const decision = claim.decision;

  if (!decision) {
    return (
      <section className="panel">
        <h2>Decision</h2>
        <p className="muted">
          {claim.status === "in_progress"
            ? "The agent is working on this claim."
            : "No decision yet."}
        </p>
      </section>
    );
  }

  return (
    <section className="panel" aria-label="Decision">
      <h2>
        Decision:{" "}
        <span className={`decision-${decision.decision}`}>
          {DECISION_LABELS[decision.decision]}
        </span>
      </h2>
      <p>{decision.reason}</p>
      <dl className="facts">
        <dt>Payout</dt>
        <dd className="mono">{formatMoney(decision.payout)}</dd>
        <dt>Policy section</dt>
        <dd>{decision.policy_section}</dd>
        <dt>Payment</dt>
        <dd>{paymentStatus(claim)}</dd>
      </dl>
      <h3 className="calculation-heading">Calculation</h3>
      <p className="calculation mono">{decision.calculation}</p>
      {claim.status === "awaiting_signoff" && (
        <SignOff
          claimId={claim.claim_id}
          payout={decision.payout}
          onSignedOff={onSignedOff}
        />
      )}
    </section>
  );
}
