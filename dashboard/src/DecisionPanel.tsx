import type { Claim } from "./api";
import { DECISION_LABELS, date, money } from "./format";
import { SignOff } from "./SignOff";

function PaymentLine({ claim }: Readonly<{ claim: Claim }>) {
  if (claim.payment) {
    const signedOff = claim.sign_off
      ? `, signed off by ${claim.sign_off.handler_name}`
      : "";
    return (
      <p className="payment">
        Paid {money(claim.payment.amount)} on {date(claim.payment.paid_at)}
        {signedOff}
      </p>
    );
  }
  if (claim.status === "awaiting_sign_off" && claim.decision) {
    return (
      <p className="payment">
        The payment of {money(claim.decision.payout)} is waiting for a handler's
        sign-off.
      </p>
    );
  }
  if (claim.decision?.decision === "approve" && claim.decision.payout > 0) {
    return <p className="payment">Not paid yet.</p>;
  }
  return null;
}

export function DecisionPanel({
  claim,
  onSignedOff,
}: Readonly<{ claim: Claim; onSignedOff: () => void }>) {
  const { decision } = claim;

  return (
    <section className="panel" aria-label="Decision">
      <h2>The agent's decision</h2>
      {decision ? (
        <>
          <p className="decision">
            <strong>{DECISION_LABELS[decision.decision]}</strong>{" "}
            <span className="mono">{money(decision.payout)}</span>
          </p>
          <p>{decision.reason}</p>
          <p className="muted">{decision.policy_section}</p>
          <PaymentLine claim={claim} />
          {claim.status === "awaiting_sign_off" && (
            <SignOff
              claimId={claim.claim_id}
              payout={decision.payout}
              onSignedOff={onSignedOff}
            />
          )}
        </>
      ) : (
        <p className="muted">No decision yet.</p>
      )}
    </section>
  );
}
