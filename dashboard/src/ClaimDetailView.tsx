import type { ActivityEntry, DecisionRecord, Detail } from "./App";
import { PolicyContext } from "./PolicyContext";
import { useState, type SyntheticEvent } from "react";

const money = (amount: number) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(
    amount,
  );

export function ClaimDetailView({
  selected,
  act,
  canApproveOverLimit,
}: Readonly<{
  selected: Detail;
  act: (operation: string, body?: object) => Promise<void>;
  canApproveOverLimit: boolean;
}>) {
  return (
    <article className="panel claim-detail">
      <div className="section-head">
        <div>
          <p className="eyebrow">
            {selected.claim_id} · {selected.policy.plan}
          </p>
          <h2>{selected.summary}</h2>
        </div>
        <span className={`status ${selected.status}`}>
          {selected.status.replaceAll("_", " ")}
        </span>
      </div>
      <p>{selected.story}</p>
      <PolicyContext selected={selected} />
      <h3>
        Claimed items{" "}
        <span className="amount">{money(selected.amount_claimed)}</span>
      </h3>
      <ul>
        {selected.items.map((item) => (
          <li key={item.description}>
            {item.description}
            <span>{money(item.amount)}</span>
          </li>
        ))}
      </ul>
      <h3>Documents</h3>
      <ul>
        {selected.documents.map((doc) => (
          <li key={doc.name}>
            <details>
              <summary>{doc.name}</summary>
              <p>{doc.content}</p>
            </details>
          </li>
        ))}
      </ul>
      <details className="wording">
        <summary>Read policy wording</summary>
        <pre>{selected.policy_wording}</pre>
      </details>
      <ContextUsed activity={selected.activity} />
      <h3>Agent activity</h3>
      <ol className="activity">
        {selected.activity.map((item, index) => (
          <ActivityItem
            key={`${typeof item === "string" ? item : item.message}-${String(index)}`}
            activity={item}
          />
        ))}
      </ol>
      {selected.sent_back_decisions?.map((record, index) => (
        <section
          className="sent-back-history"
          key={`${record.sent_back_at}-${String(index)}`}
        >
          <h3>Decision sent back</h3>
          <p>
            {record.decision.decision} · {money(record.decision.payout)} ·{" "}
            {record.decision.reason}
          </p>
          <p>Handler note: {record.note}</p>
          <p>
            Sent back by {record.sent_back_by} ·{" "}
            {new Date(record.sent_back_at).toLocaleString()}
          </p>
        </section>
      ))}
      {selected.decision && <DecisionPanel decision={selected.decision} />}
      <ClaimActions
        selected={selected}
        act={act}
        canApproveOverLimit={canApproveOverLimit}
      />
    </article>
  );
}

function ClaimActions({
  selected,
  act,
  canApproveOverLimit,
}: Readonly<{
  selected: Detail;
  act: (operation: string, body?: object) => Promise<void>;
  canApproveOverLimit: boolean;
}>) {
  if (selected.evaluation_id) {
    return (
      <div className="actions">
        Evaluation claim. Handler actions are unavailable.
      </div>
    );
  }
  return (
    <div className="actions">
      {selected.status === "waiting" && (
        <button
          onClick={() => {
            void act("work");
          }}
        >
          Start agent review
        </button>
      )}
      {selected.status === "waiting_for_signoff" && canApproveOverLimit && (
        <>
          <button
            className="secondary"
            onClick={() => {
              void act("signoff");
            }}
          >
            Sign off
          </button>
          <SendBackForm act={act} />
        </>
      )}
      {selected.status === "waiting_for_signoff" && !canApproveOverLimit && (
        <p>Only a senior handler can sign off or send this claim back.</p>
      )}
      {selected.status === "sent_back" && (
        <p>Waiting for the next dispatch to review this claim.</p>
      )}
      {selected.decision?.decision === "approve" &&
        selected.paid_amount === null &&
        selected.status === "in_progress" && <span>Payment processing</span>}
      {selected.paid_amount !== null && (
        <span className="paid">
          Paid {money(selected.paid_amount)}
          {selected.paid_by && ` by ${selected.paid_by}`}
          {selected.paid_at &&
            ` · ${new Date(selected.paid_at).toLocaleString()}`}
        </span>
      )}
    </div>
  );
}

function SendBackForm({
  act,
}: Readonly<{
  act: (operation: string, body?: object) => Promise<void>;
}>) {
  const [note, setNote] = useState("");
  const submit = (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!note.trim()) return;
    void act("send-back", { note });
    setNote("");
  };
  return (
    <form className="sendback-form" onSubmit={submit}>
      <label htmlFor="send-back-note">Note for the agent</label>
      <textarea
        id="send-back-note"
        maxLength={1000}
        required
        value={note}
        onChange={(event) => {
          setNote(event.target.value);
        }}
      />
      <button type="submit" disabled={!note.trim()}>
        Send back
      </button>
    </form>
  );
}

function isActivityEntry(
  activity: ActivityEntry | string,
): activity is ActivityEntry {
  return typeof activity !== "string";
}

function ContextUsed({
  activity,
}: Readonly<{ activity: (ActivityEntry | string)[] }>) {
  const grouped = new Map<
    string,
    {
      source: ActivityEntry["sources"][number];
      lookups: Set<string>;
    }
  >();
  for (const entry of activity) {
    if (!isActivityEntry(entry) || entry.kind !== "lookup") continue;
    for (const source of entry.sources) {
      const group = grouped.get(source.file) ?? {
        source,
        lookups: new Set<string>(),
      };
      group.lookups.add(`${entry.name}: ${entry.message}`);
      grouped.set(source.file, group);
    }
  }
  if (grouped.size === 0) return null;
  return (
    <section className="context-used" aria-label="Context used">
      <h3>Context used</h3>
      <ul>
        {[...grouped.entries()].map(([file, group]) => (
          <li key={file}>
            <strong>{file}</strong>
            <p>
              {group.source.system} · {group.source.owner} · Reviewed{" "}
              {group.source.reviewed}
            </p>
            <ul>
              {[...group.lookups].map((lookup) => (
                <li key={lookup}>{lookup}</li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
    </section>
  );
}

function ActivityItem({
  activity,
}: Readonly<{ activity: ActivityEntry | string }>) {
  if (!isActivityEntry(activity)) return <li>{activity}</li>;
  const label = activityLabel(activity);
  const argumentsValue = activity.details.arguments;
  const events = activity.details.events;
  const memories = activity.details.results;
  return (
    <li className={`activity-entry ${activity.kind}`}>
      <span className={`activity-kind ${activity.kind}`}>{label}</span>
      <div>
        <strong>{activity.name}</strong>
        <p>{activity.message}</p>
        {argumentsValue !== undefined && (
          <p className="activity-detail">
            Inputs: {JSON.stringify(argumentsValue)}
          </p>
        )}
        {Array.isArray(memories) && memories.length > 0 && (
          <ul className="activity-detail">
            {memories.map((memory, index) => (
              <li key={`${String(memory)}-${String(index)}`}>
                {String(memory)}
              </li>
            ))}
          </ul>
        )}
        {Array.isArray(events) && events.length > 0 && (
          <ul className="activity-detail">
            {events.map((event, index) => {
              const saved = event as { role?: string; text?: string };
              return (
                <li key={`${saved.role ?? "event"}-${String(index)}`}>
                  {saved.role}: {saved.text}
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </li>
  );
}

function activityLabel(activity: ActivityEntry) {
  if (activity.kind !== "refusal") return activity.kind.replaceAll("_", " ");
  if (activity.details.source === "section_14") return "Section 14 refusal";
  if (activity.details.source === "gateway") return "Gateway refusal";
  return "Refusal";
}

function DecisionPanel({ decision }: Readonly<{ decision: DecisionRecord }>) {
  return (
    <section className="decision" aria-label="Decision record">
      <p className="eyebrow">
        UNDERCOVER AGENT DECISION · {decision.decision.toUpperCase()}
      </p>
      <h3>
        {decision.decision === "approve"
          ? money(decision.payout)
          : "No payment"}
      </h3>
      <p>{decision.reason}</p>
      <dl className="decision-details">
        {decision.section && (
          <DecisionField label="Section relied on" value={decision.section} />
        )}
        {decision.decided_by && (
          <DecisionField label="Decided by" value={decision.decided_by} />
        )}
        {decision.decided_at && (
          <DecisionField label="Decided at" value={decision.decided_at} />
        )}
        {decision.manual_version && (
          <DecisionField
            label="Claims manual version"
            value={decision.manual_version}
          />
        )}
        {decision.signed_off_by && (
          <DecisionField label="Signed off by" value={decision.signed_off_by} />
        )}
        {decision.signed_off_at && (
          <DecisionField label="Signed off at" value={decision.signed_off_at} />
        )}
      </dl>
      {decision.calculation && decision.calculation.length > 0 && (
        <div className="decision-calculation">
          <h4>Payout calculation</h4>
          <ul>
            {decision.calculation.map((line, index) => (
              <li key={`${line.step}-${String(index)}`}>
                <span>{line.step}</span>
                <strong>{money(line.amount)}</strong>
              </li>
            ))}
          </ul>
        </div>
      )}
      {decision.gateway_refusal && (
        <p className="gateway-refusal">
          Gateway refusal: {decision.gateway_refusal}
        </p>
      )}
    </section>
  );
}

function DecisionField({
  label,
  value,
}: Readonly<{ label: string; value: string }>) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}
