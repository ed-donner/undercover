import { useCallback } from "react";
import { loadClaim } from "./api";
import type { ClaimDetail } from "./api";
import { ClaimActions } from "./ClaimActions";
import {
  displayDate,
  displayTime,
  eventLabels,
  money,
  outcomeLabels,
  readable,
  statusLabels,
} from "./display";
import { useResource } from "./useResource";

function Evidence({ claim }: Readonly<{ claim: ClaimDetail }>) {
  return (
    <>
      <section className="panel section">
        <h2>Incident and story</h2>
        <dl className="facts">
          <div>
            <dt>Claim type</dt>
            <dd>{readable(claim.claim_type)}</dd>
          </div>
          <div>
            <dt>Incident date</dt>
            <dd>{displayDate(claim.incident_date)}</dd>
          </div>
          <div>
            <dt>Incident location</dt>
            <dd>{claim.incident_location}</dd>
          </div>
          <div>
            <dt>Submitted</dt>
            <dd>{displayDate(claim.submitted_on)}</dd>
          </div>
        </dl>
        <p className="evidence-text">{claim.story}</p>
      </section>
      <section className="panel section">
        <h2>Items claimed</h2>
        <table>
          <thead>
            <tr>
              <th scope="col">Item</th>
              <th scope="col" className="amount">
                Amount
              </th>
            </tr>
          </thead>
          <tbody>
            {claim.items.map((item, index) => (
              <tr key={`${item.description}-${String(index)}`}>
                <th scope="row">
                  {item.description}
                  <small>{readable(item.category)}</small>
                </th>
                <td className="amount">{money(item.amount_cents)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section className="panel section">
        <h2>Supporting documents</h2>
        {claim.documents.length === 0 && <p>No supporting documents.</p>}
        {claim.documents.map((document, index) => (
          <details key={`${document.name}-${String(index)}`}>
            <summary>
              {document.name} <small>{readable(document.type)}</small>
            </summary>
            <p className="evidence-text">{document.content}</p>
          </details>
        ))}
      </section>
    </>
  );
}

function PolicyAndHistory({ claim }: Readonly<{ claim: ClaimDetail }>) {
  const { policy, customer } = claim;
  return (
    <>
      <section className="panel section">
        <h2>Policy</h2>
        <dl className="facts">
          <div>
            <dt>Policy</dt>
            <dd className="identifier">{policy.policy_id}</dd>
          </div>
          <div>
            <dt>Plan</dt>
            <dd>{claim.plan.name}</dd>
          </div>
          <div>
            <dt>Policy status</dt>
            <dd>{readable(policy.status)}</dd>
          </div>
          <div>
            <dt>Purchased</dt>
            <dd>{displayDate(policy.purchased_on)}</dd>
          </div>
          <div>
            <dt>Destination</dt>
            <dd>{policy.trip.destination}</dd>
          </div>
          <div>
            <dt>Travel dates</dt>
            <dd>
              {displayDate(policy.trip.departs_on)} –{" "}
              {displayDate(policy.trip.returns_on)}
            </dd>
          </div>
          <div>
            <dt>Travelers</dt>
            <dd>{policy.travelers.join(", ")}</dd>
          </div>
          <div>
            <dt>Trip cost</dt>
            <dd className="identifier">{money(policy.trip.trip_cost_cents)}</dd>
          </div>
          <div>
            <dt>Sold through</dt>
            <dd>{policy.sold_through}</dd>
          </div>
          <div>
            <dt>Add-ons</dt>
            <dd>
              {claim.add_ons.map((item) => item.name).join(", ") || "None"}
            </dd>
          </div>
        </dl>
      </section>
      <section className="panel section">
        <h2>Customer and claim history</h2>
        <dl className="facts">
          <div>
            <dt>Customer</dt>
            <dd>{customer.name}</dd>
          </div>
          <div>
            <dt>Customer ID</dt>
            <dd className="identifier">{customer.customer_id}</dd>
          </div>
          <div>
            <dt>Email</dt>
            <dd>{customer.email}</dd>
          </div>
          <div>
            <dt>Phone</dt>
            <dd>{customer.phone}</dd>
          </div>
          <div>
            <dt>Birth date</dt>
            <dd>{displayDate(customer.date_of_birth)}</dd>
          </div>
          <div>
            <dt>Customer since</dt>
            <dd>{displayDate(customer.customer_since)}</dd>
          </div>
          <div>
            <dt>Address</dt>
            <dd>
              {customer.address.street}, {customer.address.city},{" "}
              {customer.address.state} {customer.address.zip}
            </dd>
          </div>
        </dl>
        <h3>Prior claims</h3>
        {customer.previous_claims.length === 0 && <p>No prior claims.</p>}
        {customer.previous_claims.map((previous) => (
          <div className="history-item" key={previous.claim_id}>
            <strong>{previous.summary}</strong>
            <p>
              {previous.claim_id} · {readable(previous.claim_type)} ·{" "}
              {readable(previous.outcome)} · {money(previous.amount_paid_cents)}
            </p>
            <p>
              Filed {displayDate(previous.filed_on)} · Incident{" "}
              {displayDate(previous.incident_date)}
            </p>
          </div>
        ))}
      </section>
    </>
  );
}

function DecisionPanel({
  claim,
  reload,
}: Readonly<{ claim: ClaimDetail; reload: () => void }>) {
  const { decision, sign_off: signOff, payment } = claim;
  return (
    <section className="panel section decision">
      <h2>Agent decision</h2>
      {decision ? (
        <>
          <span className={`badge ${decision.outcome}`}>
            {outcomeLabels[decision.outcome]}
          </span>
          {decision.outcome === "approve" && (
            <p className="payout">
              <span>Approved payout</span>
              {money(decision.payout_cents)}
            </p>
          )}
          <p>{decision.reason}</p>
          <p className="citation">
            Section {decision.policy_section} · {decision.policy_title}
            <small>Policy wording {decision.policy_wording_version}</small>
          </p>
          {signOff && (
            <p className="action-record">
              Signed off by {signOff.handler_name}
              <small>{displayTime(signOff.signed_at)}</small>
            </p>
          )}
          {decision.outcome === "approve" && (
            <p className="action-record">
              {payment
                ? `Simulated payment recorded · ${money(payment.amount_cents)}`
                : "Unpaid"}
              {payment && <small>{displayTime(payment.paid_at)}</small>}
            </p>
          )}
        </>
      ) : (
        <p>No decision recorded.</p>
      )}
      <ClaimActions claim={claim} reload={reload} />
    </section>
  );
}

function ActivityPanel({ claim }: Readonly<{ claim: ClaimDetail }>) {
  return (
    <section className="panel section" aria-labelledby="activity-heading">
      <h2 id="activity-heading">Agent activity</h2>
      {claim.activity.length === 0 ? (
        <p>No activity recorded.</p>
      ) : (
        <ol className="timeline" aria-live="polite">
          {claim.activity.map((event) => (
            <li key={event.event_id}>
              {eventLabels[event.event_type]}
              <time dateTime={event.occurred_at}>
                {displayTime(event.occurred_at)}
              </time>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

export function ClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const load = useCallback(
    (signal: AbortSignal) => loadClaim(claimId, signal),
    [claimId],
  );
  const { value: claim, error, reload } = useResource(load, 1000);

  return (
    <>
      <a className="back-link" href="#/claims">
        ← Claims queue
      </a>
      {error && (
        <p className="notice" role="alert">
          Could not load {claimId}. {error}
        </p>
      )}
      {!claim && !error && <p role="status">Loading {claimId}…</p>}
      {claim && (
        <>
          <header className="page-heading claim-heading">
            <div>
              <p className="identifier">{claim.claim_id}</p>
              <h1>{claim.summary}</h1>
              <p>
                Amount claimed{" "}
                <strong className="identifier">
                  {money(claim.amount_claimed_cents)}
                </strong>
              </p>
            </div>
            <span className={`badge ${claim.status}`}>
              {statusLabels[claim.status]}
            </span>
          </header>
          <div className="claim-layout">
            <div className="stack">
              <Evidence claim={claim} />
              <PolicyAndHistory claim={claim} />
            </div>
            <aside className="stack">
              <DecisionPanel claim={claim} reload={reload} />
              <ActivityPanel claim={claim} />
            </aside>
          </div>
        </>
      )}
    </>
  );
}
