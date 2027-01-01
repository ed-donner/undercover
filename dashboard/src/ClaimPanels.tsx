import { Fragment } from "react";
import { date, money, VERDICT_LABELS, words } from "./format";
import { SignOffForm } from "./SignOffForm";
import type { Claim, Customer, Policy } from "./types";

function PaymentLine({ claim }: Readonly<{ claim: Claim }>) {
  if (claim.payment) {
    const signedOff = claim.sign_off
      ? `, signed off by ${claim.sign_off.handler_name}`
      : "";
    return (
      <p>
        Paid <span className="mono">{money(claim.payment.amount)}</span> on{" "}
        {date(claim.payment.paid_at)}
        {signedOff}
      </p>
    );
  }
  if (claim.state === "waiting_for_sign_off") {
    return (
      <p className="alert">
        The payout is over $1,000.00, so the payment waits for a handler&apos;s
        sign-off.
      </p>
    );
  }
  if (claim.decision?.decision === "approve") {
    return <p className="muted">Not paid yet</p>;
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
      <h2 id="decision-heading">Decision</h2>
      {decision ? (
        <>
          <p className="verdict">
            <span className={`verdict-${decision.decision}`}>
              {VERDICT_LABELS[decision.decision]}
            </span>
            {decision.decision === "approve" && (
              <span className="mono"> {money(decision.payout)}</span>
            )}
          </p>
          <p>{decision.reasons}</p>
          <p className="muted">Policy section: {decision.policy_section}</p>
          <PaymentLine claim={claim} />
          {claim.state === "waiting_for_sign_off" && (
            <SignOffForm claimId={claim.claim_id} onSignedOff={onSignedOff} />
          )}
        </>
      ) : (
        <p className="muted">Not decided yet</p>
      )}
    </section>
  );
}

export function StoryPanel({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel" aria-labelledby="story-heading">
      <h2 id="story-heading">The customer&apos;s story</h2>
      <blockquote className="story">{claim.story}</blockquote>
      <p className="muted">
        {words(claim.claim_type)} in {claim.incident_location} on{" "}
        {date(claim.incident_date)}, submitted {date(claim.submitted_on)}
      </p>
    </section>
  );
}

export function ItemsPanel({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel" aria-labelledby="items-heading">
      <h2 id="items-heading">Items claimed</h2>
      <table>
        <thead>
          <tr>
            <th>Item</th>
            <th>Category</th>
            <th className="number">Amount</th>
          </tr>
        </thead>
        <tbody>
          {claim.items.map((item) => (
            <tr key={item.description}>
              <td>{item.description}</td>
              <td>{words(item.category)}</td>
              <td className="number">{money(item.amount)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <th colSpan={2}>Total claimed</th>
            <td className="number">{money(claim.amount_claimed)}</td>
          </tr>
        </tfoot>
      </table>
    </section>
  );
}

export function DocumentsPanel({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel" aria-labelledby="documents-heading">
      <h2 id="documents-heading">Documents</h2>
      {claim.documents.map((document) => (
        <article key={document.name} className="document">
          <h3>
            {document.name} <span className="tag">{words(document.type)}</span>
          </h3>
          <p>{document.content}</p>
        </article>
      ))}
    </section>
  );
}

export function PolicyPanel({ policy }: Readonly<{ policy: Policy }>) {
  const { plan, trip } = policy;
  const limits: [string, string][] = [
    ["Trip cancellation and interruption", money(plan.trip_cancellation_max)],
    [
      "Trip delay",
      `${money(plan.trip_delay_max)} after ${String(plan.trip_delay_waiting_hours)} hours`,
    ],
    [
      "Baggage delay",
      `${money(plan.baggage_delay_max)} after ${String(plan.baggage_delay_waiting_hours)} hours`,
    ],
    ["Baggage and personal effects", money(plan.baggage_max)],
    ["Per-item limit", money(plan.per_item_limit)],
    ["Passport and travel documents", money(plan.passport_max)],
    ["Emergency medical", money(plan.emergency_medical_max)],
    ["Deductible", money(plan.deductible)],
  ];
  return (
    <section className="panel" aria-labelledby="policy-heading">
      <h2 id="policy-heading">Policy</h2>
      <dl className="facts">
        <dt>Policy</dt>
        <dd className="mono">{policy.policy_id}</dd>
        <dt>Plan</dt>
        <dd>{plan.name}</dd>
        <dt>Add-ons</dt>
        <dd>{policy.add_ons.map((a) => a.name).join(", ") || "None"}</dd>
        <dt>Trip</dt>
        <dd>
          {trip.destination}, {date(trip.departs_on)} to {date(trip.returns_on)}
        </dd>
        <dt>Trip cost</dt>
        <dd className="mono">{money(trip.trip_cost)}</dd>
        <dt>Travelers</dt>
        <dd>{policy.travelers.join(", ")}</dd>
        <dt>Bought</dt>
        <dd>
          {date(policy.purchased_on)} through {policy.sold_through}
        </dd>
      </dl>
      <h3>Plan limits</h3>
      <dl className="facts">
        {limits.map(([label, value]) => (
          <Fragment key={label}>
            <dt>{label}</dt>
            <dd className="mono">{value}</dd>
          </Fragment>
        ))}
      </dl>
    </section>
  );
}

export function CustomerPanel({ customer }: Readonly<{ customer: Customer }>) {
  return (
    <section className="panel" aria-labelledby="customer-heading">
      <h2 id="customer-heading">Customer</h2>
      <dl className="facts">
        <dt>Name</dt>
        <dd>{customer.name}</dd>
        <dt>Email</dt>
        <dd>{customer.email}</dd>
        <dt>Phone</dt>
        <dd className="mono">{customer.phone}</dd>
        <dt>Customer since</dt>
        <dd>{date(customer.customer_since)}</dd>
      </dl>
      <h3>Earlier claims</h3>
      {customer.previous_claims.length === 0 ? (
        <p className="muted">None</p>
      ) : (
        <ul className="history">
          {customer.previous_claims.map((c) => (
            <li key={c.claim_id}>
              <span className="mono">{c.claim_id}</span> {date(c.filed_on)}:{" "}
              {c.summary}. {words(c.outcome)}, paid{" "}
              <span className="mono">{money(c.amount_paid)}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
