import { useState } from "react";
import { useResource } from "./api";
import { ClaimDetail } from "./ClaimDetail";
import { ProcessClaim } from "./ProcessClaim";
import type { Claim, State } from "./types";
import { money, stateLabels } from "./types";
import "./styles.css";

function Instructions() {
  const { value, error } = useResource<{ text: string }>("/instructions");
  return (
    <section className="panel instructions" aria-label="Agent instructions">
      <h2>Agent instructions</h2>
      <p className="muted">Read only · Managed by UnderCover</p>
      {error && <p role="alert">{error}</p>}
      <pre>{value?.text ?? "Loading instructions…"}</pre>
    </section>
  );
}

export function App() {
  const { value: claims, error, update } = useResource<Claim[]>("/claims");
  const [selected, setSelected] = useState<string>();
  const [instructions, setInstructions] = useState(false);
  const states: State[] = [
    "waiting",
    "in_progress",
    "waiting_for_sign_off",
    "decided",
  ];
  function updateClaim(updated: Claim) {
    update((previous) =>
      previous.map((item) =>
        item.claim_id === updated.claim_id ? updated : item,
      ),
    );
  }
  return (
    <>
      <header className="topbar">
        <a className="brand" href="/" aria-label="UnderCover home">
          <span className="brand-mark">U</span>UnderCover
          <span className="brand-product">CLAIMS</span>
        </a>
        <span className="pilot-label">Travel insurance · Pilot</span>
        <button
          className="secondary"
          aria-expanded={instructions}
          onClick={() => {
            setInstructions(!instructions);
          }}
        >
          Agent instructions
        </button>
      </header>
      <main>
        <div className="page-heading">
          <div>
            <p className="eyebrow">Claims operations</p>
            <h1>Claims workspace</h1>
            <p className="muted">Every claim. A clear next step.</p>
          </div>
          <span className="live-indicator">Updates automatically</span>
        </div>
        {instructions && <Instructions />}
        <section className="stats" aria-label="Queue summary">
          {states.map((state) => (
            <div className={`stat ${state}`} key={state}>
              <span className="number">
                {claims?.filter((claim) => claim.state === state).length ?? "—"}
              </span>
              <span>{stateLabels[state]}</span>
            </div>
          ))}
        </section>
        <div className={`workspace ${selected ? "has-selection" : ""}`}>
          <section className="queue panel" aria-label="Claims queue">
            <div className="section-heading">
              <h2>Claims queue</h2>
              <span className="muted">
                {claims ? `${String(claims.length)} claims` : "Loading"}
              </span>
            </div>
            {error && <p role="alert">{error}</p>}
            {!claims && !error && <p role="status">Loading claims…</p>}
            {claims?.length === 0 && <p>No claims in the queue.</p>}
            <ul className="claim-list">
              {claims?.map((claim) => (
                <li className="claim-item" key={claim.claim_id}>
                  <button
                    className="claim-row"
                    aria-pressed={selected === claim.claim_id}
                    onClick={() => {
                      setSelected(claim.claim_id);
                    }}
                  >
                    <span className="row-title">
                      <span className="identifier">{claim.claim_id}</span>
                      <span className={`badge ${claim.state}`}>
                        {stateLabels[claim.state]}
                      </span>
                    </span>
                    <strong>{claim.customer_name}</strong>
                    <span>{claim.source.summary}</span>
                    <span className="row-footer">
                      <span>
                        {claim.source.claim_type.replaceAll("_", " ")}
                      </span>
                      <span className="number">
                        {money(claim.source.amount_claimed)}
                      </span>
                    </span>
                    {claim.decision && (
                      <span className="outcome">
                        Decision: {claim.decision.outcome}
                      </span>
                    )}
                  </button>
                  <ProcessClaim claim={claim} onUpdate={updateClaim} />
                </li>
              ))}
            </ul>
          </section>
          {selected ? (
            <ClaimDetail key={selected} claimId={selected} />
          ) : (
            <section className="empty-detail panel">
              <p className="eyebrow">Ready for review</p>
              <h2>A complete picture of every claim</h2>
              <p>
                Select a claim to review the evidence, follow the agent’s
                activity and see its decision.
              </p>
              <p className="serif">Clarity at every step.</p>
            </section>
          )}
        </div>
      </main>
      <footer>
        UnderCover Travel Insurance{" "}
        <span>All amounts in USD · Simulated payments</span>
      </footer>
    </>
  );
}
