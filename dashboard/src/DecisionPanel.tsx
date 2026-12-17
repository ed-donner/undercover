import { useState, type SubmitEvent } from "react";
import { listHandlers, signOffClaim, type Claim } from "./api";
import { OUTCOME_LABELS, money, time } from "./format";
import { usePolling } from "./usePolling";

function SignOff({
  claim,
  onSignedOff,
}: Readonly<{ claim: Claim; onSignedOff: () => void }>) {
  const { data: handlers } = usePolling(listHandlers, null);
  const [handlerId, setHandlerId] = useState("");
  const [error, setError] = useState<string>();
  const payout = claim.decision?.payout ?? 0;
  const eligible = (handlers ?? []).filter((h) => h.can_approve_over_limit);
  const chosen = handlerId || eligible[0]?.handler_id || "";

  const submit = (event: SubmitEvent) => {
    event.preventDefault();
    signOffClaim(claim.claim_id, chosen).then(
      onSignedOff,
      (reason: unknown) => {
        setError(String(reason));
      },
    );
  };

  return (
    <form className="sign-off" onSubmit={submit}>
      <p>
        <strong>Payment waiting for sign-off.</strong> A payout over $1,000
        needs a handler's sign-off before it is paid.
      </p>
      <label htmlFor="handler">Handler</label>
      <select
        id="handler"
        value={chosen}
        onChange={(event) => {
          setHandlerId(event.target.value);
        }}
      >
        {eligible.map((handler) => (
          <option key={handler.handler_id} value={handler.handler_id}>
            {handler.name}
          </option>
        ))}
      </select>
      <button type="submit" disabled={!chosen}>
        Sign off and pay {money(payout)}
      </button>
      {error && <p className="error">{error}</p>}
    </form>
  );
}

function Payment({ claim }: Readonly<{ claim: Claim }>) {
  if (claim.payment) {
    return (
      <p className="paid">
        Paid <span className="mono">{money(claim.payment.amount)}</span> at{" "}
        {time(claim.payment.paid_at)}
        {claim.sign_off && `, signed off by ${claim.sign_off.handler_name}`}.
      </p>
    );
  }
  if (claim.decision?.decision === "approve") {
    return <p className="muted">Not paid yet.</p>;
  }
  return null;
}

export function DecisionPanel({
  claim,
  onSignedOff,
}: Readonly<{ claim: Claim; onSignedOff: () => void }>) {
  const { decision } = claim;
  return (
    <section className="panel" aria-labelledby="decision-heading">
      <h2 id="decision-heading">The agent's decision</h2>
      {decision === null ? (
        <p className="muted">
          {claim.status === "waiting"
            ? "The agent hasn't worked this claim yet."
            : "The agent is working on this claim."}
        </p>
      ) : (
        <>
          <p className="outcome">
            {OUTCOME_LABELS[decision.decision]}
            {decision.decision === "approve" && (
              <span className="mono"> {money(decision.payout)}</span>
            )}
          </p>
          <p>{decision.reason}</p>
          <p className="muted">Policy section: {decision.policy_section}</p>
          {claim.status === "awaiting_sign_off" ? (
            <SignOff claim={claim} onSignedOff={onSignedOff} />
          ) : (
            <Payment claim={claim} />
          )}
        </>
      )}
    </section>
  );
}
