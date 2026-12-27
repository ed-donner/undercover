import { useCallback } from "react";
import {
  type Claim,
  type ClaimHistory,
  getClaim,
  getClaimHistory,
  getPolicy,
  type Policy,
} from "./api";
import { StatusChip } from "./Chips";
import { DecisionPanel } from "./Decision";
import { day, label, money } from "./format";
import { Loaded } from "./Loaded";
import { Panel } from "./Panel";
import { Reads } from "./Reads";
import { Steps } from "./Steps";
import { usePolling } from "./usePolling";

export function ClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const claim = usePolling(useCallback(() => getClaim(claimId), [claimId]));
  return (
    <Loaded state={claim} what={`claim ${claimId}`}>
      {(data) => <ClaimView claim={data} onChange={claim.refresh} />}
    </Loaded>
  );
}

function ClaimView({
  claim,
  onChange,
}: Readonly<{ claim: Claim; onChange: () => void }>) {
  const { customer_id: customerId, policy_id: policyId } = claim;
  const history = usePolling(
    useCallback(() => getClaimHistory(customerId), [customerId]),
    null,
  );
  const policy = usePolling(
    useCallback(() => getPolicy(policyId), [policyId]),
    null,
  );

  return (
    <>
      <div className="title">
        <h1 className="mono">{claim.claim_id}</h1>
        <StatusChip status={claim.status} />
      </div>
      <p className="muted">
        {history.data?.name ?? claim.customer_id} · {label(claim.claim_type)} in{" "}
        {claim.incident_location} on {day(claim.incident_date)} · submitted{" "}
        {day(claim.submitted_on)}
      </p>
      <div className="columns">
        <div className="column">
          <Panel title="Story">
            <p className="summary">{claim.summary}</p>
            <p>{claim.story}</p>
          </Panel>
          <Panel title="Items claimed">
            <Items claim={claim} />
          </Panel>
          <Panel title="Documents">
            {claim.documents.map((document) => (
              <article key={document.name} className="document">
                <h3>{document.name}</h3>
                <p className="muted">{label(document.type)}</p>
                <p>{document.content}</p>
              </article>
            ))}
          </Panel>
          <Panel title="Policy">
            <Loaded state={policy} what="the policy">
              {(data) => <PolicyFacts policy={data} />}
            </Loaded>
          </Panel>
          <Panel title="Earlier claims">
            <Loaded state={history} what="the claim history">
              {(data) => <History history={data} />}
            </Loaded>
          </Panel>
        </div>
        <div className="column">
          <Panel title="Decision">
            <DecisionPanel claim={claim} onChange={onChange} />
          </Panel>
          <Panel title="What the agent read">
            <Reads reads={claim.reads} />
          </Panel>
          <Panel title="The agent's steps">
            <Steps claimId={claim.claim_id} />
          </Panel>
        </div>
      </div>
    </>
  );
}

function Items({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <table>
      <thead>
        <tr>
          <th>Item</th>
          <th>Category</th>
          <th className="amount">Amount</th>
        </tr>
      </thead>
      <tbody>
        {claim.items.map((item) => (
          <tr key={`${item.description} ${String(item.amount)}`}>
            <td>{item.description}</td>
            <td>{label(item.category)}</td>
            <td className="amount number">{money(item.amount)}</td>
          </tr>
        ))}
      </tbody>
      <tfoot>
        <tr>
          <th scope="row" colSpan={2}>
            Total claimed
          </th>
          <td className="amount number">{money(claim.amount_claimed)}</td>
        </tr>
      </tfoot>
    </table>
  );
}

function PolicyFacts({ policy }: Readonly<{ policy: Policy }>) {
  const { trip } = policy;
  return (
    <dl className="facts">
      <dt>Policy</dt>
      <dd className="mono">{policy.policy_id}</dd>
      <dt>Plan</dt>
      <dd>{label(policy.plan)}</dd>
      <dt>Add-ons</dt>
      <dd>
        {policy.add_ons.length > 0
          ? policy.add_ons.map(label).join(", ")
          : "None"}
      </dd>
      <dt>Trip</dt>
      <dd>
        {trip.destination}, {day(trip.departs_on)} to {day(trip.returns_on)}
      </dd>
      <dt>Trip cost</dt>
      <dd className="number">{money(trip.trip_cost)}</dd>
      <dt>Travelers</dt>
      <dd>{policy.travelers.join(", ")}</dd>
      <dt>Bought</dt>
      <dd>
        {day(policy.purchased_on)} through {policy.sold_through}
      </dd>
    </dl>
  );
}

function History({ history }: Readonly<{ history: ClaimHistory }>) {
  if (history.previous_claims.length === 0) {
    return <p className="muted">No earlier claims.</p>;
  }
  return (
    <table>
      <thead>
        <tr>
          <th>Claim</th>
          <th>Filed</th>
          <th>Summary</th>
          <th>Outcome</th>
          <th className="amount">Paid</th>
        </tr>
      </thead>
      <tbody>
        {history.previous_claims.map((previous) => (
          <tr key={previous.claim_id}>
            <td className="mono">{previous.claim_id}</td>
            <td>{day(previous.filed_on)}</td>
            <td>{previous.summary}</td>
            <td>{label(previous.outcome)}</td>
            <td className="amount number">{money(previous.amount_paid)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
