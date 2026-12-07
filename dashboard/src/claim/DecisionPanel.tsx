import { useState } from "react";
import { postJson, type Claim, type Handler } from "../api";
import { money, sentenceCase } from "../format";

function handlerName(handlers: Handler[], handlerId: string): string {
  return handlers.find((h) => h.handler_id === handlerId)?.name ?? handlerId;
}

function SignOff({
  claim,
  handlers,
  onSignedOff,
}: Readonly<{ claim: Claim; handlers: Handler[]; onSignedOff: () => void }>) {
  const [handlerId, setHandlerId] = useState(handlers[0].handler_id);

  async function signOff() {
    await postJson(`/api/claims/${claim.claim_id}/sign-off`, {
      handler_id: handlerId,
    });
    onSignedOff();
  }

  return (
    <div className="sign-off">
      <p>
        The payout is over $1,000.00, so the payment waits for a handler to sign
        off.
      </p>
      <label>
        Handler{" "}
        <select
          value={handlerId}
          onChange={(event) => {
            setHandlerId(event.target.value);
          }}
        >
          {handlers.map((handler) => (
            <option key={handler.handler_id} value={handler.handler_id}>
              {handler.name}
            </option>
          ))}
        </select>
      </label>
      <button type="button" onClick={() => void signOff()}>
        Sign off
      </button>
    </div>
  );
}

function Payment({
  claim,
  handlers,
}: Readonly<{ claim: Claim; handlers: Handler[] }>) {
  if (claim.paid_amount === null) {
    return <p className="note">Not paid.</p>;
  }
  return (
    <p>
      Paid <span className="mono">{money(claim.paid_amount)}</span>
      {claim.signed_off_by &&
        ` after sign-off by ${handlerName(handlers, claim.signed_off_by)}`}
      .
    </p>
  );
}

export function DecisionPanel({
  claim,
  handlers,
  onSignedOff,
}: Readonly<{ claim: Claim; handlers: Handler[]; onSignedOff: () => void }>) {
  if (!claim.decision) {
    return (
      <section className="panel">
        <h2>Decision</h2>
        <p className="note">No decision yet.</p>
      </section>
    );
  }
  return (
    <section className="panel">
      <h2>Decision</h2>
      <p className="decision">
        {sentenceCase(claim.decision)}
        {claim.payout !== null && (
          <span className="mono"> {money(claim.payout)}</span>
        )}
      </p>
      <p>{claim.reason}</p>
      <p className="note">Policy section: {claim.policy_section}</p>
      {claim.status !== "awaiting_signoff" && (
        <Payment claim={claim} handlers={handlers} />
      )}
      {claim.status === "awaiting_signoff" && handlers.length > 0 && (
        <SignOff claim={claim} handlers={handlers} onSignedOff={onSignedOff} />
      )}
    </section>
  );
}
