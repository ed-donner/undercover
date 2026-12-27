import { useState } from "react";
import { type Claim, listHandlers, signOffClaim } from "./api";
import { DecisionChip } from "./Chips";
import { errorMessage, money, when } from "./format";
import { usePolling } from "./usePolling";

function waitingNote(claim: Claim): string {
  if (claim.status === "left_for_handler") {
    return "The agent could not decide this claim, so it is left for a handler.";
  }
  if (claim.status === "in_progress")
    return "The agent is working on this claim.";
  return claim.failures > 0
    ? "The agent's last attempt failed, so the claim is back in the queue."
    : "The agent has not started this claim yet.";
}

function paymentNote(claim: Claim): string | null {
  if (claim.payment) {
    return `Paid ${money(claim.payment.amount)} on ${when(claim.payment.paid_at)}`;
  }
  if (claim.decision?.decision !== "approve") return null;
  return claim.status === "waiting_for_sign_off"
    ? "Waiting for a handler's sign-off"
    : "Not paid yet";
}

export function DecisionPanel({
  claim,
  onChange,
}: Readonly<{ claim: Claim; onChange: () => void }>) {
  const { decision, sign_off: signOff } = claim;
  if (!decision) return <p className="muted">{waitingNote(claim)}</p>;
  const payment = paymentNote(claim);
  return (
    <>
      <div className="decision-head">
        <DecisionChip decision={decision.decision} />
        <span className="number payout">{money(decision.payout)}</span>
      </div>
      <p>{decision.reason}</p>
      <dl className="facts">
        <dt>Rests on</dt>
        <dd>{decision.policy_section}</dd>
        <dt>Decided</dt>
        <dd>{when(decision.decided_at)}</dd>
        {signOff && (
          <>
            <dt>Sign-off</dt>
            <dd>
              Signed off by {signOff.handler_name} on{" "}
              {when(signOff.signed_off_at)}
            </dd>
          </>
        )}
        {payment && (
          <>
            <dt>Payment</dt>
            <dd>{payment}</dd>
          </>
        )}
      </dl>
      {claim.status === "waiting_for_sign_off" && (
        <SignOffForm
          claimId={claim.claim_id}
          payout={decision.payout}
          onSignedOff={onChange}
        />
      )}
    </>
  );
}

function SignOffForm({
  claimId,
  payout,
  onSignedOff,
}: Readonly<{ claimId: string; payout: number; onSignedOff: () => void }>) {
  const handlers = usePolling(listHandlers, null);
  const [handlerId, setHandlerId] = useState("");
  const [error, setError] = useState<string>();

  return (
    <form
      className="sign-off"
      onSubmit={(event) => {
        event.preventDefault();
        signOffClaim(claimId, handlerId).then(
          onSignedOff,
          (reason: unknown) => {
            setError(errorMessage(reason));
          },
        );
      }}
    >
      <p>
        This payout is over the approval limit, so it is paid once a handler
        signs it off.
      </p>
      <label>
        Handler{" "}
        <select
          value={handlerId}
          onChange={(event) => {
            setHandlerId(event.target.value);
          }}
        >
          <option value="">Choose a handler</option>
          {handlers.data
            ?.filter((handler) => handler.can_approve_over_limit)
            .map((handler) => (
              <option key={handler.handler_id} value={handler.handler_id}>
                {handler.name}
              </option>
            ))}
        </select>
      </label>
      <button type="submit" disabled={!handlerId}>
        Sign off and pay {money(payout)}
      </button>
      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}
    </form>
  );
}
