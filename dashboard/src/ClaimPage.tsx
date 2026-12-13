import { useCallback, useEffect, useState } from "react";
import {
  type Claim,
  type Customer,
  type Handler,
  type Policy,
  type Step,
  getClaim,
  getCustomer,
  getPolicy,
  listHandlers,
  signOffAndPay,
} from "./api";
import { label, money } from "./format";
import { StatePill } from "./StatePill";

const REFRESH_MS = 2000;

function Background({ claim }: Readonly<{ claim: Claim }>) {
  const [policy, setPolicy] = useState<Policy | null>(null);
  const [customer, setCustomer] = useState<Customer | null>(null);

  useEffect(() => {
    void getPolicy(claim.policy_id).then(setPolicy);
    void getCustomer(claim.customer_id).then(setCustomer);
  }, [claim.policy_id, claim.customer_id]);

  if (!policy || !customer) return null;
  return (
    <section className="panel">
      <h2>Policy and customer</h2>
      <p>
        {customer.name}, customer since {customer.customer_since}. Plan{" "}
        <strong>{label(policy.plan)}</strong>
        {policy.add_ons.length > 0 &&
          `, add-ons: ${policy.add_ons.map(label).join(", ")}`}
        . Trip to {policy.trip.destination}, {policy.trip.departs_on} to{" "}
        {policy.trip.returns_on}, bought {policy.purchased_on}.
      </p>
      <h3>Earlier claims</h3>
      {customer.previous_claims.length === 0 ? (
        <p className="muted">None.</p>
      ) : (
        <ul>
          {customer.previous_claims.map((previous) => (
            <li key={previous.claim_id}>
              <span className="mono">{previous.filed_on}</span>{" "}
              {previous.summary}, {previous.outcome}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function DecisionPanel({
  claim,
  onSignedOff,
}: Readonly<{
  claim: Claim;
  onSignedOff: () => void;
}>) {
  const [handlers, setHandlers] = useState<Handler[]>([]);
  const [handlerId, setHandlerId] = useState("");
  const { decision } = claim;

  useEffect(() => {
    void listHandlers().then((result) => {
      setHandlers(result);
      setHandlerId(result[0]?.handler_id ?? "");
    });
  }, []);

  if (!decision) return null;
  const sign = () => {
    void signOffAndPay(claim.claim_id, handlerId, decision.payout).then(
      onSignedOff,
    );
  };

  return (
    <section className="panel">
      <h2>Decision</h2>
      <p className="mono big">
        {label(decision.decision)}
        {decision.decision === "approve" && ` ${money(decision.payout)}`}
      </p>
      <p>{decision.explanation}</p>
      <p className="muted">Policy: {decision.policy_section}</p>
      {claim.paid !== null && <p>Paid {money(claim.paid)}.</p>}
      {claim.state === "awaiting_sign_off" && (
        <div className="signoff">
          <p>
            This payout is over the $1,000 limit. The payment waits until a
            handler signs off.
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
          <button type="button" onClick={sign}>
            Sign off and pay {money(decision.payout)}
          </button>
        </div>
      )}
    </section>
  );
}

function Details({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel">
      <h2>The claim</h2>
      <p className="muted">
        {label(claim.claim_type)}, incident {claim.incident_date} in{" "}
        {claim.incident_location}, submitted {claim.submitted_on}
      </p>
      <p>{claim.story}</p>
      <table>
        <tbody>
          {claim.items.map((item) => (
            <tr key={item.description}>
              <td>{item.description}</td>
              <td>{label(item.category)}</td>
              <td className="num mono">{money(item.amount)}</td>
            </tr>
          ))}
          <tr>
            <th colSpan={2}>Total claimed</th>
            <td className="num mono">{money(claim.amount_claimed)}</td>
          </tr>
        </tbody>
      </table>
      <h3>Documents</h3>
      {claim.documents.map((document) => (
        <details key={document.name}>
          <summary>{document.name}</summary>
          <p>{document.content}</p>
        </details>
      ))}
    </section>
  );
}

function SectionsRead({ claim }: Readonly<{ claim: Claim }>) {
  const reads = claim.steps.filter((step) => step.kind === "read");
  if (reads.length === 0) return null;
  return (
    <section className="panel">
      <h2>Sections read</h2>
      <ul>
        {reads.map((step, index) => (
          <li key={index}>{step.text}</li>
        ))}
      </ul>
    </section>
  );
}

const STEP_CLASSES: Record<Step["kind"], string> = {
  tool: "mono",
  read: "",
  reply: "reply",
  error: "error",
};

function Steps({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel">
      <h2>What the agent did</h2>
      {claim.steps.length === 0 ? (
        <p className="muted">No steps yet.</p>
      ) : (
        <ol className="steps">
          {claim.steps.map((step, index) => (
            <li key={index} className={STEP_CLASSES[step.kind]}>
              {step.kind === "read" ? `Read ${step.text}` : step.text}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

export function ClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const [claim, setClaim] = useState<Claim | null>(null);
  const reload = useCallback(() => {
    void getClaim(claimId).then(setClaim);
  }, [claimId]);
  const inProgress = claim?.state === "in_progress";

  useEffect(() => {
    reload();
  }, [reload]);

  useEffect(() => {
    if (!inProgress) return;
    const timer = setInterval(reload, REFRESH_MS);
    return () => {
      clearInterval(timer);
    };
  }, [inProgress, reload]);

  if (!claim) return <p>Loading the claim</p>;
  return (
    <>
      <div className="heading">
        <a href="#/">Back to the queue</a>
        <h1 className="mono">{claim.claim_id}</h1>
        <StatePill state={claim.state} />
      </div>
      <DecisionPanel claim={claim} onSignedOff={reload} />
      <SectionsRead claim={claim} />
      <Steps claim={claim} />
      <Details claim={claim} />
      <Background claim={claim} />
    </>
  );
}
