import type { Claim, Customer, Policy } from "../api";
import { money, sentenceCase } from "../format";

export function ClaimStory({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <>
      <section className="panel">
        <h2>The customer's story</h2>
        <p className="note">
          Incident on <span className="mono">{claim.incident_date}</span> in{" "}
          {claim.incident_location}. Submitted{" "}
          <span className="mono">{claim.submitted_on}</span>.
        </p>
        <p>{claim.story}</p>
      </section>
      <section className="panel">
        <h2>Items claimed</h2>
        <table>
          <tbody>
            {claim.items.map((item) => (
              <tr key={item.description}>
                <td>{item.description}</td>
                <td>{sentenceCase(item.category)}</td>
                <td className="mono number">{money(item.amount)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section className="panel">
        <h2>Documents</h2>
        {claim.documents.map((document) => (
          <article key={document.name} className="document">
            <h3>{document.name}</h3>
            <p>{document.content}</p>
          </article>
        ))}
      </section>
    </>
  );
}

export function PolicyPanel({ policy }: Readonly<{ policy: Policy }>) {
  return (
    <section className="panel">
      <h2>Policy</h2>
      <dl className="facts">
        <dt>Policy</dt>
        <dd className="mono">{policy.policy_id}</dd>
        <dt>Plan</dt>
        <dd>{policy.plan_details.name}</dd>
        <dt>Add-ons</dt>
        <dd>{policy.add_ons.map(sentenceCase).join(", ") || "None"}</dd>
        <dt>Trip</dt>
        <dd>
          {policy.trip.destination},{" "}
          <span className="mono">
            {policy.trip.departs_on} to {policy.trip.returns_on}
          </span>
        </dd>
        <dt>Trip cost</dt>
        <dd className="mono">{money(policy.trip.trip_cost)}</dd>
        <dt>Travelers</dt>
        <dd>{policy.travelers.join(", ")}</dd>
        <dt>Bought</dt>
        <dd className="mono">{policy.purchased_on}</dd>
      </dl>
    </section>
  );
}

export function HistoryPanel({ customer }: Readonly<{ customer: Customer }>) {
  return (
    <section className="panel">
      <h2>Claim history</h2>
      {customer.previous_claims.length === 0 ? (
        <p className="note">No earlier claims.</p>
      ) : (
        <ul className="history">
          {customer.previous_claims.map((previous) => (
            <li key={previous.claim_id}>
              <span className="mono">{previous.filed_on}</span>{" "}
              {previous.summary}. {sentenceCase(previous.outcome)},{" "}
              <span className="mono">{money(previous.amount_paid)}</span>.
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
