import { useCallback } from "react";
import { api } from "./api";
import { formatDate, formatMoney, humanize } from "./format";
import { usePoll } from "./usePoll";

export function PolicyPanel({ policyId }: Readonly<{ policyId: string }>) {
  const load = useCallback(() => api.getPolicy(policyId), [policyId]);
  const [policy] = usePoll(load, null);
  if (!policy) return null;
  const plan = policy.plan_details;

  return (
    <section className="panel" aria-label="Policy">
      <h2>Policy</h2>
      <dl className="facts">
        <dt>Plan</dt>
        <dd>{plan.name}</dd>
        <dt>Policy</dt>
        <dd className="mono">{policy.policy_id}</dd>
        <dt>Bought</dt>
        <dd>
          {formatDate(policy.purchased_on)}, through {policy.sold_through}
        </dd>
        <dt>Trip</dt>
        <dd>
          {policy.trip.destination}, {formatDate(policy.trip.departs_on)} to{" "}
          {formatDate(policy.trip.returns_on)}
        </dd>
        <dt>Trip cost</dt>
        <dd className="mono">{formatMoney(policy.trip.trip_cost)}</dd>
        <dt>Travelers</dt>
        <dd>{policy.travelers.join(", ")}</dd>
        <dt>Add-ons</dt>
        <dd>
          {policy.add_on_details.length === 0
            ? "None"
            : policy.add_on_details.map((a) => a.name).join(", ")}
        </dd>
        <dt>Deductible</dt>
        <dd>
          <span className="mono">{formatMoney(plan.deductible)}</span>, on{" "}
          {plan.deductible_applies_to.map(humanize).join(" and ").toLowerCase()}
        </dd>
      </dl>
      <h3 className="limits-heading">Plan limits</h3>
      <dl className="facts">
        <dt>Trip cancellation</dt>
        <dd className="mono">{formatMoney(plan.trip_cancellation_max)}</dd>
        <dt>Trip delay</dt>
        <dd>
          <span className="mono">{formatMoney(plan.trip_delay_max)}</span> after{" "}
          {plan.trip_delay_waiting_hours} hours
        </dd>
        <dt>Baggage delay</dt>
        <dd>
          <span className="mono">{formatMoney(plan.baggage_delay_max)}</span>{" "}
          after {plan.baggage_delay_waiting_hours} hours
        </dd>
        <dt>Baggage</dt>
        <dd>
          <span className="mono">{formatMoney(plan.baggage_max)}</span>, up to{" "}
          <span className="mono">{formatMoney(plan.per_item_limit)}</span> an
          item
        </dd>
        <dt>Passport</dt>
        <dd className="mono">{formatMoney(plan.passport_max)}</dd>
        <dt>Emergency medical</dt>
        <dd className="mono">{formatMoney(plan.emergency_medical_max)}</dd>
      </dl>
    </section>
  );
}

export function CustomerPanel({
  customerId,
}: Readonly<{ customerId: string }>) {
  const load = useCallback(() => api.getCustomer(customerId), [customerId]);
  const [customer] = usePoll(load, null);
  if (!customer) return null;

  return (
    <section className="panel" aria-label="Customer">
      <h2>Customer</h2>
      <dl className="facts">
        <dt>Name</dt>
        <dd>{customer.name}</dd>
        <dt>Customer since</dt>
        <dd>{formatDate(customer.customer_since)}</dd>
      </dl>
      <h3 className="limits-heading">Earlier claims</h3>
      {customer.previous_claims.length === 0 ? (
        <p className="muted">None</p>
      ) : (
        <table className="table">
          <tbody>
            {customer.previous_claims.map((earlier) => (
              <tr key={earlier.claim_id}>
                <td className="nowrap">
                  <span className="mono">{earlier.claim_id}</span>
                  <div className="muted">{formatDate(earlier.filed_on)}</div>
                </td>
                <td>
                  {earlier.summary}
                  <div className="muted">
                    {humanize(earlier.claim_type)}, {earlier.outcome}
                  </div>
                </td>
                <td className="number mono">
                  {formatMoney(earlier.amount_paid)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
