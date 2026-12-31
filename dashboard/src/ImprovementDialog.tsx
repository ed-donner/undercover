import type { Action } from "./Improvement";

export function ImprovementDialog({
  action,
  reason,
  setReason,
  busy,
  onConfirm,
  onCancel,
}: Readonly<{
  action: Action;
  reason: string;
  setReason: (value: string) => void;
  busy: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}>) {
  const review = action.type === "decision";
  return (
    <div className="confirm-backdrop">
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="improvement-confirm-title"
        className="panel confirm-dialog"
      >
        <h3 id="improvement-confirm-title">{title(action)}</h3>
        <p>{description(action)}</p>
        {review && (
          <ReviewReason action={action} reason={reason} setReason={setReason} />
        )}
        <button
          disabled={!canConfirm(action, reason, busy)}
          onClick={onConfirm}
        >
          {busy ? "Saving…" : "Confirm"}
        </button>
        <button className="secondary" disabled={busy} onClick={onCancel}>
          Cancel
        </button>
      </section>
    </div>
  );
}

function ReviewReason({
  action,
  reason,
  setReason,
}: Readonly<{
  action: Extract<Action, { type: "decision" }>;
  reason: string;
  setReason: (value: string) => void;
}>) {
  const label =
    action.decision === "approve" ? "Approval note" : "Reason for rejection";
  return (
    <label>
      {label}
      <textarea
        required
        maxLength={2000}
        value={reason}
        onChange={(event) => {
          setReason(event.target.value);
        }}
        rows={4}
      />
    </label>
  );
}

function title(action: Action): string {
  if (action.type === "start") return "Start an improvement round?";
  if (action.type === "stop") return "Stop this improvement round?";
  if (action.decision === "approve") return "Approve this proposal?";
  return "Reject this proposal?";
}

function description(action: Action): string {
  if (action.type === "start")
    return "The improver will run its baseline evaluations and may propose a configuration for review.";
  if (action.type === "stop")
    return "The current version will remain in place unless the trial verdict has already been recorded.";
  if (action.decision === "approve")
    return "The approved configuration or recipe will be saved and the round will continue.";
  return "The improver will receive your reason and may propose a revised change.";
}

function canConfirm(action: Action, reason: string, busy: boolean): boolean {
  if (busy) return false;
  if (action.type !== "decision") return true;
  return reason.trim().length > 0 && reason.trim().length <= 2000;
}
