import { type SyntheticEvent, useState } from "react";
import { type Claim, fetchHandlers, type Handler, signOff } from "./api";
import { DecisionBadge } from "./Badges";
import { dollars, time } from "./format";
import { errorMessage, useApi } from "./useApi";

interface Props {
  claim: Claim;
  onChange: () => void;
}

function SignOffForm({
  claim,
  handlers,
  onChange,
}: Readonly<Props & { handlers: Handler[] }>) {
  const [handlerId, setHandlerId] = useState("");
  const [error, setError] = useState<string>();

  const submit = (event: SyntheticEvent) => {
    event.preventDefault();
    setError(undefined);
    signOff(claim.claim_id, handlerId).then(onChange, (failure: unknown) => {
      setError(errorMessage(failure));
    });
  };

  return (
    <form className="sign-off" onSubmit={submit}>
      <label htmlFor="handler">Handler</label>
      <select
        id="handler"
        value={handlerId}
        onChange={(event) => {
          setHandlerId(event.target.value);
        }}
      >
        <option value="">Choose your name</option>
        {handlers
          .filter((handler) => handler.can_approve_over_limit)
          .map((handler) => (
            <option key={handler.handler_id} value={handler.handler_id}>
              {handler.name}
            </option>
          ))}
      </select>
      <button type="submit" disabled={!handlerId}>
        Sign off and pay
      </button>
      {error && (
        <p className="alert" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}

function PaymentState({
  claim,
  handlers,
  onChange,
}: Readonly<Props & { handlers: Handler[] }>) {
  if (claim.paid_amount !== null && claim.paid_at) {
    return (
      <p>
        Paid <span className="mono">{dollars(claim.paid_amount)}</span> on{" "}
        {time(claim.paid_at)}
      </p>
    );
  }
  if (claim.status === "waiting_for_sign_off") {
    return (
      <>
        <p className="alert">
          The payment is blocked until a handler signs off, because the payout
          is over $1,000.
        </p>
        <SignOffForm claim={claim} handlers={handlers} onChange={onChange} />
      </>
    );
  }
  return <p className="muted">Not paid yet.</p>;
}

function Payment({ claim, onChange }: Readonly<Props>) {
  const { data: handlers = [] } = useApi(fetchHandlers, null);
  const signer = handlers.find((h) => h.handler_id === claim.signed_off_by);

  return (
    <>
      {claim.signed_off_at && (
        <p>
          Signed off by {signer?.name ?? claim.signed_off_by} on{" "}
          {time(claim.signed_off_at)}
        </p>
      )}
      <PaymentState claim={claim} handlers={handlers} onChange={onChange} />
    </>
  );
}

export function DecisionPanel({ claim, onChange }: Readonly<Props>) {
  return (
    <section className="panel" aria-labelledby="the-decision">
      <h2 id="the-decision">The agent's decision</h2>
      {claim.decision ? (
        <>
          <p className="decision-line">
            <DecisionBadge decision={claim.decision} />
            {claim.decision === "approve" && claim.payout !== null && (
              <span className="mono payout">{dollars(claim.payout)}</span>
            )}
          </p>
          <p>{claim.reason}</p>
          <p className="muted">{claim.policy_section}</p>
          {claim.decision === "approve" && (
            <Payment claim={claim} onChange={onChange} />
          )}
        </>
      ) : (
        <p className="muted">The agent hasn't decided this claim yet.</p>
      )}
    </section>
  );
}
