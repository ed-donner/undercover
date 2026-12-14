import { useState } from "react";
import type { ClaimDetail, HandlerRecord } from "../api";
import { formatUsd, statusLabel } from "../api";

interface ClaimDetailPanelProps {
  claim: ClaimDetail | null;
  handlers: HandlerRecord[];
  signingOff: boolean;
  onSignOff: (claimId: string, handlerId: string, amount: number) => void;
}

function decisionSummary(claim: ClaimDetail): string {
  if (claim.status === "left_for_handler") return "Left for handler";
  if (!claim.decision) return "Pending";
  if (claim.paid) return "Paid";
  if (claim.sign_off_required && !claim.signed_off) {
    return "Blocked pending sign-off";
  }
  if (claim.decision === "approve") return "Approved, unpaid";
  return "No payment due";
}

function uniqueSectionsRead(
  claim: ClaimDetail,
): { key: string; label: string }[] {
  const seen = new Set<string>();
  const sections: { key: string; label: string }[] = [];
  for (const step of claim.steps) {
    if (step.step_type !== "read") continue;
    const key = `${step.summary}:${step.detail}`;
    if (!seen.has(key)) {
      seen.add(key);
      sections.push({
        key,
        label: step.detail ? `${step.summary} — ${step.detail}` : step.summary,
      });
    }
  }
  return sections;
}

function DecisionCard({
  claim,
  handlers,
  signingOff,
  onSignOff,
}: Readonly<
  Pick<ClaimDetailPanelProps, "handlers" | "signingOff" | "onSignOff"> & {
    claim: ClaimDetail;
  }
>) {
  const [handlerId, setHandlerId] = useState(
    handlers.at(0)?.handler_id ?? "HND-01",
  );
  const selectedHandler = handlers.some((h) => h.handler_id === handlerId)
    ? handlerId
    : (handlers.at(0)?.handler_id ?? "HND-01");
  const payout = claim.payout ?? 0;

  return (
    <div className="decision-box">
      <div className="decision-grid">
        <div>
          <p className="kv-label">Decision</p>
          <p className="kv-value">{claim.decision ?? "Pending"}</p>
        </div>
        <div>
          <p className="kv-label">Payout</p>
          <p className="kv-value mono">
            {claim.payout === null ? "Pending" : formatUsd(claim.payout)}
          </p>
        </div>
        <div>
          <p className="kv-label">Policy section</p>
          <p className="kv-value">{claim.policy_section ?? "Pending"}</p>
        </div>
        <div>
          <p className="kv-label">Payment</p>
          <p className="kv-value">{decisionSummary(claim)}</p>
        </div>
      </div>
      {claim.rationale ? <p>{claim.rationale}</p> : null}
      {claim.failure_reason ? (
        <p className="muted">
          Handler note: {claim.failure_reason} (attempts: {claim.attempts})
        </p>
      ) : null}
      {claim.signed_off_by ? (
        <p className="muted">
          Signed off by <span className="mono">{claim.signed_off_by}</span>
        </p>
      ) : null}
      {claim.status === "waiting_for_sign_off" ? (
        <div className="signoff-row">
          <label htmlFor="handler-select" className="kv-label">
            Handler sign-off
          </label>
          <select
            id="handler-select"
            className="select-input"
            value={selectedHandler}
            onChange={(event) => {
              setHandlerId(event.target.value);
            }}
          >
            {handlers.map((handler) => (
              <option key={handler.handler_id} value={handler.handler_id}>
                {handler.name} ({handler.handler_id})
              </option>
            ))}
          </select>
          <button
            type="button"
            className="btn btn-primary"
            disabled={signingOff}
            onClick={() => {
              onSignOff(claim.claim_id, selectedHandler, payout);
            }}
          >
            {signingOff ? "Signing off..." : "Sign off and pay"}
          </button>
        </div>
      ) : null}
    </div>
  );
}

export function ClaimDetailPanel({
  claim,
  handlers,
  signingOff,
  onSignOff,
}: Readonly<ClaimDetailPanelProps>) {
  if (!claim) {
    return (
      <section className="panel">
        <p className="muted">Select a claim from the queue to view details.</p>
      </section>
    );
  }

  const sectionsRead = uniqueSectionsRead(claim);

  return (
    <div className="detail-stack">
      <section className="panel">
        <div className="detail-header">
          <div>
            <span className="mono muted">{claim.claim_id}</span>
            <h2 className="detail-title">{claim.summary}</h2>
            <p className="muted">
              {claim.incident_location} · Incident {claim.incident_date} ·
              Submitted {claim.submitted_on}
            </p>
          </div>
          <span className={`badge badge-${claim.status}`}>
            {statusLabel(claim.status)}
          </span>
        </div>

        <DecisionCard
          claim={claim}
          handlers={handlers}
          signingOff={signingOff}
          onSignOff={onSignOff}
        />
      </section>

      <section className="panel">
        <h3 className="panel-heading">Sections read ({sectionsRead.length})</h3>
        {sectionsRead.length === 0 ? (
          <p className="muted">No guidance sections read yet.</p>
        ) : (
          <ul className="section-chips">
            {sectionsRead.map((section) => (
              <li key={section.key} className="section-chip">
                {section.label}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="panel">
        <h3 className="panel-heading">Agent activity ({claim.steps.length})</h3>
        {claim.steps.length === 0 ? (
          <p className="muted">No agent steps recorded yet.</p>
        ) : (
          <ol className="step-list">
            {claim.steps.map((step) => (
              <li key={step.id} className="step-row">
                <div className="step-header">
                  <span>{step.summary}</span>
                  <span className="mono muted">{step.step_type}</span>
                </div>
                {step.detail ? (
                  <p className="step-detail">{step.detail}</p>
                ) : null}
              </li>
            ))}
          </ol>
        )}
      </section>

      <section className="panel">
        <h3 className="panel-heading">Customer story and items</h3>
        <p>{claim.story}</p>
        <ul className="item-list">
          {claim.items.map((item) => (
            <li
              key={`${item.description}-${String(item.amount)}`}
              className="item-row"
            >
              <span>
                {item.description} ({item.category})
              </span>
              <span className="mono">{formatUsd(item.amount)}</span>
            </li>
          ))}
        </ul>
      </section>

      <section className="panel">
        <h3 className="panel-heading">
          Attached documents ({claim.documents.length})
        </h3>
        <div className="detail-stack">
          {claim.documents.map((doc) => (
            <div key={doc.name} className="subcard">
              <p className="kv-value">
                {doc.name} <span className="mono muted">({doc.type})</span>
              </p>
              <p className="step-detail">{doc.content}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="panel">
        <h3 className="panel-heading">Policy and customer record</h3>
        <div className="two-col">
          <div className="subcard">
            <p className="kv-value">
              {claim.policy.plan_details.name}{" "}
              <span className="mono muted">({claim.policy.policy_id})</span>
            </p>
            <p className="muted">
              Trip: {claim.policy.trip.destination} (
              {claim.policy.trip.departs_on} to {claim.policy.trip.returns_on})
            </p>
            <p className="muted">
              Deductible:{" "}
              <span className="mono">
                {formatUsd(claim.policy.plan_details.deductible)}
              </span>{" "}
              · Per-item limit:{" "}
              <span className="mono">
                {formatUsd(claim.policy.plan_details.per_item_limit)}
              </span>
            </p>
            <p className="muted">
              Add-ons:{" "}
              {claim.policy.add_ons.length > 0
                ? claim.policy.add_ons.join(", ")
                : "None"}
            </p>
          </div>
          <div className="subcard">
            <p className="kv-value">
              {claim.customer.name}{" "}
              <span className="mono muted">({claim.customer.customer_id})</span>
            </p>
            <p className="muted">
              Customer since {claim.customer.customer_since} ·{" "}
              {claim.customer.address.city}, {claim.customer.address.state}
            </p>
            <p className="muted">
              Prior claims: {claim.customer.previous_claims.length}
            </p>
            {claim.customer.previous_claims.map((prev) => (
              <p key={prev.claim_id} className="step-detail">
                <span className="mono">{prev.claim_id}</span> ({prev.filed_on}
                ): {prev.summary} — {prev.outcome} {formatUsd(prev.amount_paid)}
              </p>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}
