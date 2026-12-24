import { useResource } from "./api";
import { PaymentControls } from "./PaymentControls";
import { RecordView } from "./RecordView";
import type { Activity, Claim, Json } from "./types";
import { money, stateLabels } from "./types";

function RelatedRecord({
  title,
  path,
}: Readonly<{ title: string; path: string }>) {
  const { value, error } = useResource<Record<string, Json>>(path);
  return (
    <section className="panel">
      <h3>{title}</h3>
      {error && <p role="alert">{error}</p>}
      {value ? (
        <RecordView record={value} />
      ) : (
        <p>Loading {title.toLowerCase()}…</p>
      )}
    </section>
  );
}

function DecisionView({ claim }: Readonly<{ claim: Claim }>) {
  const { value: wording } = useResource<{ text: string }>("/policy-wording");
  const decision = claim.decision;
  if (!decision)
    return (
      <section className="panel">
        <h3>Decision</h3>
        <p>
          {claim.state === "in_progress"
            ? "The agent is working on this claim."
            : "Awaiting agent processing."}
        </p>
      </section>
    );
  const sections = wording?.text
    .split(/(?=^## \d+\.)/m)
    .filter((section) =>
      decision.policy_references.some((number) =>
        section.startsWith(`## ${String(number)}.`),
      ),
    );
  return (
    <section className="panel decision">
      <div className="section-heading">
        <h3>Agent decision</h3>
        <span className={`badge ${decision.outcome}`}>{decision.outcome}</span>
      </div>
      <p className="payout number">{money(decision.payout)}</p>
      <p>{decision.explanation}</p>
      <h4>Payout calculation</h4>
      <p className="prewrap">{decision.calculation}</p>
      <h4>Policy references</h4>
      <p>Sections {decision.policy_references.join(", ")}</p>
      {sections?.map((section) => (
        <pre className="policy-text" key={section}>
          {section}
        </pre>
      ))}
      <p>
        <strong>Payment: </strong>
        {claim.payment
          ? `Paid ${money(claim.payment.amount)} (simulated)`
          : "Unpaid"}
      </p>
      {claim.sign_off && (
        <p>
          Signed off by {claim.sign_off.handler_id} · {claim.sign_off.timestamp}{" "}
          · {money(claim.sign_off.amount)}
        </p>
      )}
      {claim.payment && <p>Payment recorded {claim.payment.timestamp}</p>}
      <details>
        <summary>Full policy wording</summary>
        <pre className="policy-text">{wording?.text}</pre>
      </details>
    </section>
  );
}

function ActivityView({ claimId }: Readonly<{ claimId: string }>) {
  const { value, error } = useResource<Activity[]>(
    `/claims/${claimId}/activity`,
  );
  return (
    <section className="panel">
      <h3>Agent activity</h3>
      <p className="muted">Operational steps update automatically.</p>
      {error && <p role="alert">{error}</p>}
      {!value?.length && <p>No activity recorded.</p>}
      <ol className="activity" aria-label="Claim activity">
        {value?.map((event) => (
          <li key={event.id}>
            <span className={`event-kind ${event.kind}`}>
              {event.kind.replaceAll("_", " ")}
            </span>
            <p>{event.summary}</p>
            <time dateTime={event.timestamp}>
              {new Date(event.timestamp).toLocaleString("en-US")}
            </time>
            <small>Thread {event.thread_id}</small>
          </li>
        ))}
      </ol>
    </section>
  );
}

export function ClaimDetail({ claimId }: Readonly<{ claimId: string }>) {
  const {
    value: claim,
    error,
    update,
  } = useResource<Claim>(`/claims/${claimId}`);
  return (
    <article className="detail" aria-label="Claim detail">
      {error && <p role="alert">{error}</p>}
      {claim ? (
        <>
          <header className="detail-heading">
            <div>
              <p className="eyebrow">Claim review</p>
              <h2>{claim.claim_id}</h2>
              <p>{claim.customer_name}</p>
            </div>
            <span className={`badge ${claim.state}`}>
              {stateLabels[claim.state]}
            </span>
          </header>
          <DecisionView claim={claim} />
          {claim.decision?.outcome === "approve" && !claim.payment && (
            <PaymentControls claim={claim} onUpdate={update} />
          )}
          <ActivityView claimId={claimId} />
          <section className="panel">
            <h3>Claim evidence</h3>
            <RecordView record={claim.source} />
          </section>
          <RelatedRecord
            title="Policy and trip"
            path={`/policies/${claim.source.policy_id}`}
          />
          <RelatedRecord
            title="Customer and claim history"
            path={`/customers/${claim.source.customer_id}`}
          />
          <RelatedRecord title="Plans and add-ons" path="/plans" />
        </>
      ) : (
        <p role="status">Loading claim…</p>
      )}
    </article>
  );
}
