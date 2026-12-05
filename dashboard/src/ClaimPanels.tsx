import { useEffect, useState, type SyntheticEvent } from "react";
import {
  listHandlers,
  signOff,
  type Claim,
  type CustomerHistory,
  type Handler,
  type Policy,
  type Step,
} from "./api";
import { DecisionBadge } from "./Badges";
import { dateTime, humanize, money } from "./format";

function SignOffForm({
  claimId,
  onSignedOff,
}: Readonly<{ claimId: string; onSignedOff: () => void }>) {
  const [handlers, setHandlers] = useState<Handler[]>([]);
  const [handlerId, setHandlerId] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    void listHandlers().then(setHandlers);
  }, []);

  const submit = (event: SyntheticEvent) => {
    event.preventDefault();
    setBusy(true);
    setFailed(false);
    signOff(claimId, handlerId).then(onSignedOff, () => {
      setBusy(false);
      setFailed(true);
    });
  };

  return (
    <form className="signoff" onSubmit={submit}>
      <label>
        Handler
        <select
          value={handlerId}
          onChange={(event) => {
            setHandlerId(event.target.value);
          }}
        >
          <option value="">Choose a handler</option>
          {handlers.map((handler) => (
            <option key={handler.handler_id} value={handler.handler_id}>
              {handler.name}
            </option>
          ))}
        </select>
      </label>
      <button type="submit" disabled={!handlerId || busy}>
        Sign off and pay
      </button>
      {failed && <p role="alert">The sign-off did not go through.</p>}
    </form>
  );
}

function PaymentState({
  claim,
  onSignedOff,
}: Readonly<{ claim: Claim; onSignedOff: () => void }>) {
  return (
    <>
      {claim.sign_off && (
        <p>
          Signed off by {claim.sign_off.handler_name} on{" "}
          {dateTime(claim.sign_off.signed_off_at)}.
        </p>
      )}
      {claim.payment && (
        <p>
          Paid <span className="mono">{money(claim.payment.amount)}</span> on{" "}
          {dateTime(claim.payment.paid_at)}.
        </p>
      )}
      {!claim.payment && claim.status === "decided" && (
        <p className="muted">Not paid yet.</p>
      )}
      {claim.status === "waiting_for_signoff" && (
        <>
          <p>
            The payout is over $1,000.00, so the payment waits for a handler's
            sign-off.
          </p>
          <SignOffForm claimId={claim.claim_id} onSignedOff={onSignedOff} />
        </>
      )}
    </>
  );
}

export function DecisionPanel({
  claim,
  onSignedOff,
}: Readonly<{ claim: Claim; onSignedOff: () => void }>) {
  const { decision } = claim;
  return (
    <section className="panel decision-panel" aria-labelledby="decision">
      <h2 id="decision">Decision</h2>
      {decision ? (
        <>
          <div className="decision-head">
            <DecisionBadge decision={decision.decision} />
            <span className="payout">{money(decision.payout)}</span>
          </div>
          <p>
            <strong>{decision.policy_section}</strong>
          </p>
          <p>{decision.reason}</p>
          {decision.decision === "approve" && (
            <PaymentState claim={claim} onSignedOff={onSignedOff} />
          )}
        </>
      ) : (
        <p className="muted">
          No decision yet.
          {claim.status === "in_progress" &&
            " The agent is working on this claim."}
        </p>
      )}
    </section>
  );
}

export function ItemsPanel({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel" aria-labelledby="items">
      <h2 id="items">Items claimed</h2>
      <table>
        <thead>
          <tr>
            <th scope="col">Item</th>
            <th scope="col">Category</th>
            <th scope="col" className="number">
              Amount
            </th>
          </tr>
        </thead>
        <tbody>
          {claim.items.map((item) => (
            <tr key={item.description}>
              <td>{item.description}</td>
              <td>{humanize(item.category)}</td>
              <td className="number mono">{money(item.amount)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <th scope="row" colSpan={2}>
              Total
            </th>
            <td className="number mono">{money(claim.amount_claimed)}</td>
          </tr>
        </tfoot>
      </table>
    </section>
  );
}

export function DocumentsPanel({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel" aria-labelledby="documents">
      <h2 id="documents">Documents</h2>
      {claim.documents.length ? (
        <ul className="documents">
          {claim.documents.map((document) => (
            <li key={document.name}>
              <strong>{document.name}</strong>{" "}
              <span className="muted">{humanize(document.type)}</span>
              <p>{document.content}</p>
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">No documents attached.</p>
      )}
    </section>
  );
}

export function PolicyPanel({ policy }: Readonly<{ policy: Policy }>) {
  const { plan, trip } = policy;
  return (
    <section className="panel" aria-labelledby="policy">
      <h2 id="policy">Policy</h2>
      <dl className="terms">
        <dt>Policy</dt>
        <dd className="mono">{policy.policy_id}</dd>
        <dt>Plan</dt>
        <dd>{plan.name}</dd>
        <dt>Add-ons</dt>
        <dd>
          {policy.add_ons.map((addOn) => addOn.name).join(", ") || "None"}
        </dd>
        <dt>Trip</dt>
        <dd>{trip.destination}</dd>
        <dt>Dates</dt>
        <dd>
          {trip.departs_on} to {trip.returns_on}
        </dd>
        <dt>Trip cost</dt>
        <dd className="mono">{money(trip.trip_cost)}</dd>
        <dt>Travelers</dt>
        <dd>{policy.travelers.join(", ")}</dd>
        <dt>Bought</dt>
        <dd>{policy.purchased_on}</dd>
        <dt>Deductible</dt>
        <dd className="mono">{money(plan.deductible)}</dd>
        <dt>Per-item limit</dt>
        <dd className="mono">{money(plan.per_item_limit)}</dd>
      </dl>
    </section>
  );
}

export function HistoryPanel({
  history,
}: Readonly<{ history: CustomerHistory }>) {
  return (
    <section className="panel" aria-labelledby="history">
      <h2 id="history">{history.name}'s earlier claims</h2>
      {history.previous_claims.length ? (
        <ul className="plain-list">
          {history.previous_claims.map((previous) => (
            <li key={previous.claim_id}>
              <span className="mono">{previous.claim_id}</span>,{" "}
              {previous.filed_on}: {previous.summary}.{" "}
              {humanize(previous.outcome)},{" "}
              <span className="mono">{money(previous.amount_paid)}</span> paid.
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">No earlier claims.</p>
      )}
    </section>
  );
}

function StepBody({ step }: Readonly<{ step: Step }>) {
  if (step.kind === "tool_result") {
    const split = step.text.indexOf(": ");
    return (
      <details>
        <summary>Result from {step.text.slice(0, split)}</summary>
        <pre>{step.text.slice(split + 2)}</pre>
      </details>
    );
  }
  if (step.kind === "tool_call") return <code>{step.text}</code>;
  return <p>{step.text}</p>;
}

const stepLabels: Record<Step["kind"], string> = {
  message: "Agent",
  tool_call: "Tool call",
  tool_result: "Tool result",
};

export function StepsPanel({ steps }: Readonly<{ steps: Step[] }>) {
  return (
    <section className="panel" aria-labelledby="steps">
      <h2 id="steps">The agent's steps</h2>
      {steps.length ? (
        <ol className="steps">
          {steps.map((step) => (
            <li className="step" key={step.step_id}>
              <div>
                <div className="step-kind">{stepLabels[step.kind]}</div>
                <StepBody step={step} />
              </div>
            </li>
          ))}
        </ol>
      ) : (
        <p className="muted">The agent has not worked this claim yet.</p>
      )}
    </section>
  );
}
