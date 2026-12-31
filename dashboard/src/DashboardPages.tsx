import { useEffect, useState, type Dispatch, type SetStateAction } from "react";
import { apiRequest as request } from "./auth";
import { ClaimDetailView } from "./ClaimDetailView";
import { Configuration } from "./Configuration";
import { Scoreboard } from "./Scoreboard";
import { Settings } from "./Settings";
import { RunPlanView } from "./RunPlanView";
import { Improvement } from "./Improvement";
import type { Claim, Detail, Run, Page } from "./App";
import type { Handler } from "./auth";

interface PageContentProps {
  readonly page: Page;
  readonly handler: Handler;
  readonly claims: Claim[];
  readonly selected: Detail | null;
  readonly run: Run | null;
  readonly setPage: Dispatch<SetStateAction<Page>>;
  readonly loadDetail: (claimId: string) => Promise<void>;
  readonly act: (operation: string, body?: object) => Promise<void>;
  readonly startDispatch: (concurrency: number) => Promise<void>;
}

export function PageContent(props: PageContentProps) {
  switch (props.page) {
    case "configuration":
      return <Configuration />;
    case "settings":
      return <Settings canEdit={props.handler.can_approve_over_limit} />;
    case "improvement":
      return <Improvement handler={props.handler} />;
    case "scoreboard":
      return (
        <Scoreboard
          onOpenClaim={(claimId) => {
            props.setPage("claims");
            void props.loadDetail(claimId);
          }}
        />
      );
    case "claims":
      return <ClaimsPage {...props} />;
  }
}

function ClaimsPage({
  claims,
  selected,
  run,
  handler,
  loadDetail,
  act,
  startDispatch,
}: PageContentProps) {
  return (
    <div className="workspace">
      <section className="panel queue" aria-label="Claims queue">
        <div className="section-head">
          <div>
            <p className="eyebrow">WORK QUEUE</p>
            <h2>Claims</h2>
          </div>
          <span className="count">{claims.length}</span>
        </div>
        <div className="claim-list">
          {claims.map((claim) => (
            <button
              className={`claim-row ${selected?.claim_id === claim.claim_id ? "active" : ""}`}
              key={claim.claim_id}
              onClick={() => {
                void loadDetail(claim.claim_id);
              }}
            >
              <span>
                <strong>{claim.claim_id}</strong>
                <span className="summary">{claim.summary}</span>
              </span>
              <span className={`status ${claim.status}`}>
                {claim.status.replaceAll("_", " ")}
              </span>
            </button>
          ))}
        </div>
        <RunPlanView
          run={run}
          startDispatch={(value) => {
            void startDispatch(value);
          }}
        />
      </section>
      <section className="detail-column">
        {selected ? (
          <ClaimDetailView
            selected={selected}
            act={act}
            canApproveOverLimit={handler.can_approve_over_limit}
          />
        ) : (
          <div className="panel empty">
            <p className="eyebrow">CLAIM DETAILS</p>
            <h2>Select a claim</h2>
            <p>
              Choose a claim from the queue to review its story, documents and
              agent activity.
            </p>
          </div>
        )}
        <ClaimInstructions />
      </section>
    </div>
  );
}

function ClaimInstructions() {
  const [instructions, setInstructions] = useState("");
  useEffect(() => {
    let active = true;
    void request<{ claim_instructions: string }>("/api/instructions")
      .then((result) => {
        if (active) setInstructions(result.claim_instructions);
      })
      .catch(() => {
        if (active)
          setInstructions("Could not load the claim-agent instructions.");
      });
    return () => {
      active = false;
    };
  }, []);
  return (
    <section
      className="panel instructions"
      aria-label="Claim agent instructions"
    >
      <p className="eyebrow">CLAIM AGENT INSTRUCTIONS · READ ONLY</p>
      <pre>{instructions || "Loading claim-agent instructions…"}</pre>
    </section>
  );
}
