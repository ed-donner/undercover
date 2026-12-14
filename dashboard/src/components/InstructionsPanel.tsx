import type { AgentInstructions, PolicyWording } from "../api";
import { formatUsd } from "../api";

interface InstructionsPanelProps {
  instructions: AgentInstructions | null;
  wording: PolicyWording | null;
}

export function InstructionsPanel({
  instructions,
  wording,
}: Readonly<InstructionsPanelProps>) {
  return (
    <div className="detail-stack">
      <section className="panel">
        <h2 className="panel-heading">Queue instructions (read only)</h2>
        {instructions ? (
          <>
            <p className="muted">
              Model: <span className="mono">{instructions.model}</span> ·
              Sign-off threshold:{" "}
              <span className="mono">
                {formatUsd(instructions.payout_approval_limit)}
              </span>
            </p>
            <pre className="pre-block">{instructions.queue_instructions}</pre>
          </>
        ) : (
          <p className="muted">Loading instructions...</p>
        )}
      </section>
      <section className="panel">
        <h2 className="panel-heading">
          Claim handler instructions (read only)
        </h2>
        {instructions ? (
          <pre className="pre-block">{instructions.claim_instructions}</pre>
        ) : (
          <p className="muted">Loading instructions...</p>
        )}
      </section>
      <section className="panel">
        <h2 className="panel-heading">
          Policy wording {wording ? `(v${wording.version})` : ""}
        </h2>
        {wording ? (
          <pre className="pre-block">{wording.content}</pre>
        ) : (
          <p className="muted">Loading policy wording...</p>
        )}
      </section>
    </div>
  );
}
