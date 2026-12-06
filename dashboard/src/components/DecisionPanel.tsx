import type { ClaimDetail } from "../api";
import { clock, date, decisionLabels, money } from "../format";

type DetailProps = Readonly<{ detail: ClaimDetail }>;

function PaymentState({ detail }: DetailProps) {
  const { decision, payment, claim } = detail;
  if (payment) {
    const by = payment.signed_off_by
      ? `, signed off by ${payment.signed_off_by.name}`
      : "";
    return (
      <p className="payment paid">
        Paid {money(payment.amount)}
        {by}
      </p>
    );
  }
  if (claim.status === "awaiting_sign_off") {
    return (
      <p className="payment held">
        Payment of {money(decision?.payout ?? 0)} waiting for a handler's
        sign-off
      </p>
    );
  }
  if (decision?.decision === "approve") {
    return <p className="payment">Not paid yet</p>;
  }
  return null;
}

export function DecisionPanel({ detail }: DetailProps) {
  const { decision } = detail;
  return (
    <section className="panel" aria-labelledby="decision-heading">
      <h2 id="decision-heading">Decision</h2>
      {decision ? (
        <>
          <p className="decision-line">
            <span className={`badge decision-${decision.decision}`}>
              {decisionLabels[decision.decision]}
            </span>
            <span className="mono payout">{money(decision.payout)}</span>
          </p>
          <p>{decision.reason}</p>
          <p className="section-ref">{decision.policy_section}</p>
          <PaymentState detail={detail} />
          <p className="quiet">
            Decided {date(decision.decided_at)} at {clock(decision.decided_at)}
          </p>
        </>
      ) : (
        <p className="quiet">No decision yet.</p>
      )}
    </section>
  );
}
