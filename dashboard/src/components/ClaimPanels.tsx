import type { ClaimDetail } from "../api";
import { date, money, words } from "../format";

type DetailProps = Readonly<{ detail: ClaimDetail }>;

export function ClaimFacts({ detail }: DetailProps) {
  const { claim } = detail;
  return (
    <section className="panel" aria-labelledby="story-heading">
      <h2 id="story-heading">The customer's story</h2>
      <blockquote className="story">{claim.story}</blockquote>
      <dl className="facts">
        <dt>Incident</dt>
        <dd>
          {date(claim.incident_date)}, {claim.incident_location}
        </dd>
        <dt>Submitted</dt>
        <dd>{date(claim.submitted_on)}</dd>
        <dt>Type</dt>
        <dd>{words(claim.claim_type)}</dd>
      </dl>
    </section>
  );
}

export function Items({ detail }: DetailProps) {
  const { claim } = detail;
  return (
    <section className="panel" aria-labelledby="items-heading">
      <h2 id="items-heading">Items claimed</h2>
      <table>
        <thead>
          <tr>
            <th scope="col">Item</th>
            <th scope="col">Category</th>
            <th scope="col" className="amount">
              Amount
            </th>
          </tr>
        </thead>
        <tbody>
          {claim.items.map((item) => (
            <tr key={item.description}>
              <td>{item.description}</td>
              <td>{words(item.category)}</td>
              <td className="amount mono">{money(item.amount)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <th scope="row" colSpan={2}>
              Total claimed
            </th>
            <td className="amount mono">{money(claim.amount_claimed)}</td>
          </tr>
        </tfoot>
      </table>
    </section>
  );
}

export function Documents({ detail }: DetailProps) {
  return (
    <section className="panel" aria-labelledby="documents-heading">
      <h2 id="documents-heading">Documents</h2>
      {detail.claim.documents.map((document) => (
        <article key={document.name} className="document">
          <h3>
            {document.name}{" "}
            <span className="quiet">{words(document.type)}</span>
          </h3>
          <p>{document.content}</p>
        </article>
      ))}
    </section>
  );
}

export function PolicyPanel({ detail }: DetailProps) {
  const { policy, plan, add_ons } = detail;
  return (
    <section className="panel" aria-labelledby="policy-heading">
      <h2 id="policy-heading">
        Policy <span className="mono">{policy.policy_id}</span>
      </h2>
      <dl className="facts">
        <dt>Plan</dt>
        <dd>{plan.name}</dd>
        <dt>Add-ons</dt>
        <dd>
          {add_ons.length ? add_ons.map((a) => a.name).join(", ") : "None"}
        </dd>
        <dt>Bought</dt>
        <dd>
          {date(policy.purchased_on)}, {policy.sold_through}
        </dd>
        <dt>Trip</dt>
        <dd>
          {policy.trip.destination}, {date(policy.trip.departs_on)} to{" "}
          {date(policy.trip.returns_on)}
        </dd>
        <dt>Trip cost</dt>
        <dd className="mono">{money(policy.trip.trip_cost)}</dd>
        <dt>Travelers</dt>
        <dd>{policy.travelers.join(", ")}</dd>
        <dt>Deductible</dt>
        <dd className="mono">{money(plan.deductible)}</dd>
      </dl>
    </section>
  );
}

export function HistoryPanel({ detail }: DetailProps) {
  const { customer } = detail;
  return (
    <section className="panel" aria-labelledby="history-heading">
      <h2 id="history-heading">{customer.name}</h2>
      <p className="quiet">Customer since {date(customer.customer_since)}</p>
      <h3>Earlier claims</h3>
      {customer.previous_claims.length ? (
        <ul className="history">
          {customer.previous_claims.map((previous) => (
            <li key={previous.claim_id}>
              <span className="mono">{previous.claim_id}</span>{" "}
              {date(previous.incident_date)}: {previous.summary}.{" "}
              {words(previous.outcome)}, paid{" "}
              <span className="mono">{money(previous.amount_paid)}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="quiet">None.</p>
      )}
    </section>
  );
}
