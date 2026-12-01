import { api } from "./api";
import { formatMoney, formatPercent } from "./format";
import { usePoll } from "./usePoll";

const REFRESH_MS = 3000;

function Tile({
  label,
  value,
  detail,
}: Readonly<{ label: string; value: number; detail: string }>) {
  return (
    <div className="tile">
      <span className="tile-label">{label}</span>
      <span className="tile-value">{formatPercent(value)}</span>
      <span className="tile-detail">{detail}</span>
    </div>
  );
}

export function AccuracyPanel() {
  const [accuracy] = usePoll(api.getAccuracy, REFRESH_MS);

  return (
    <section className="panel" aria-label="Accuracy">
      <h2>Accuracy against the handlers</h2>
      {accuracy?.overall_accuracy == null ||
      accuracy.decision_accuracy === null ||
      accuracy.payout_accuracy === null ? (
        <p className="muted">No claims have been decided yet.</p>
      ) : (
        <div className="tiles">
          <Tile
            label="Overall"
            value={accuracy.overall_accuracy}
            detail="The average of the decision and payout accuracy"
          />
          <Tile
            label="Decisions"
            value={accuracy.decision_accuracy}
            detail={`${String(accuracy.decisions_right)} of ${String(accuracy.claims)} decisions match the handlers'`}
          />
          <Tile
            label="Payouts"
            value={accuracy.payout_accuracy}
            detail={`${formatMoney(accuracy.agent_total)} paid out, against the handlers' ${formatMoney(accuracy.handler_total)}`}
          />
        </div>
      )}
    </section>
  );
}
