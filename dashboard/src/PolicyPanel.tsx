import { type ClaimHistory, type Policy, useApi } from "./api";
import { date, money, words } from "./format";

export function PolicyPanel({
  policyId,
  customerId,
}: Readonly<{ policyId: string; customerId: string }>) {
  const { data: policy } = useApi<Policy>(`/api/policies/${policyId}`, null);
  const { data: history } = useApi<ClaimHistory>(
    `/api/customers/${customerId}/claims`,
    null,
  );

  return (
    <>
      <section className="panel" aria-label="Policy">
        <h2>
          Policy <span className="mono muted">{policyId}</span>
        </h2>
        {policy && (
          <dl className="facts">
            <div>
              <dt>Plan</dt>
              <dd>{policy.plan_details.name}</dd>
            </div>
            <div>
              <dt>Add-ons</dt>
              <dd>
                {policy.add_on_details.map((a) => a.name).join(", ") || "None"}
              </dd>
            </div>
            <div>
              <dt>Trip</dt>
              <dd>
                {policy.trip.destination}, {date(policy.trip.departs_on)} to{" "}
                {date(policy.trip.returns_on)}
              </dd>
            </div>
            <div>
              <dt>Travelers</dt>
              <dd>{policy.travelers.join(", ")}</dd>
            </div>
            <div>
              <dt>Bought</dt>
              <dd>{date(policy.purchased_on)}</dd>
            </div>
          </dl>
        )}
      </section>
      <section className="panel" aria-label="Claim history">
        <h2>Earlier claims</h2>
        {history?.previous_claims.length ? (
          <table>
            <tbody>
              {history.previous_claims.map((previous) => (
                <tr key={previous.claim_id}>
                  <td className="mono">{previous.claim_id}</td>
                  <td>
                    {previous.summary}
                    <div className="muted">
                      {words(previous.claim_type)}, filed{" "}
                      {date(previous.filed_on)}, {previous.outcome}
                    </div>
                  </td>
                  <td className="num">{money(previous.amount_paid)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="muted">{history ? "No earlier claims." : "Loading"}</p>
        )}
      </section>
    </>
  );
}
