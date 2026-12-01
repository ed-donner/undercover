import { api } from "./api";
import type { Result } from "./api";
import {
  DECISION_LABELS,
  STATUS_LABELS,
  STATUSES,
  formatCount,
  formatEuros,
  formatMoney,
  formatPercent,
  formatSeconds,
} from "./format";
import { ResetData } from "./ResetData";
import { RunPanel } from "./RunPanel";
import { StatusBadge } from "./StatusBadge";
import { usePoll } from "./usePoll";

const REFRESH_MS = 3000;

function Match({ label, right }: Readonly<{ label: string; right: boolean }>) {
  return (
    <span className={right ? "match match-right" : "match match-wrong"}>
      {right ? "✓" : "✗"} {label}
    </span>
  );
}

function Accuracy({ result }: Readonly<{ result: Result | undefined }>) {
  if (result?.handler_decision == null || result.handler_payout === null) {
    return null;
  }
  const handler = `Handler: ${DECISION_LABELS[result.handler_decision]}, ${formatMoney(result.handler_payout)}`;
  return (
    <div title={handler} className="matches">
      <Match label="Decision" right={result.decision_correct === true} />
      <Match label="Payout" right={result.payout_correct === true} />
    </div>
  );
}

function Effort({ result }: Readonly<{ result: Result | undefined }>) {
  if (result?.seconds == null) {
    return (
      <>
        <td />
        <td />
        <td />
      </>
    );
  }
  return (
    <>
      <td className="number mono">
        {formatSeconds(result.seconds)}
        {result.attempts > 1 && (
          <div className="muted">{result.attempts} attempts</div>
        )}
      </td>
      <td className="number mono">
        {formatCount(result.input_tokens ?? 0)} /{" "}
        {formatCount(result.output_tokens ?? 0)}
      </td>
      <td className="number mono">
        {result.cost_eur === null
          ? "Not converted"
          : formatEuros(result.cost_eur)}
      </td>
    </>
  );
}

export function Queue() {
  const [claims, refresh] = usePoll(api.listClaims, REFRESH_MS);
  const [results, refreshResults] = usePoll(api.listResults, REFRESH_MS);
  const [accuracy, refreshAccuracy] = usePoll(api.getAccuracy, REFRESH_MS);
  const byClaim = new Map(results?.map((r) => [r.claim_id, r]));
  const overall = accuracy?.overall_accuracy ?? null;
  const reset = () => {
    refresh();
    refreshResults();
    refreshAccuracy();
  };

  if (!claims) return <p className="muted">Loading the queue</p>;

  return (
    <>
      <div className="queue-header">
        <h1>Claims queue</h1>
        <ResetData onReset={reset} />
      </div>
      <section className="counts" aria-label="Claims by state">
        {STATUSES.map((status) => (
          <div key={status} className={`count count-${status}`}>
            <span className="count-number">
              {claims.filter((c) => c.status === status).length}
            </span>
            <span>{STATUS_LABELS[status]}</span>
          </div>
        ))}
        <div className="count count-accuracy">
          <span className="count-number">
            {overall === null ? "—" : formatPercent(overall)}
          </span>
          <span>Σ decision + payout accuracy compared to actual decisions</span>
        </div>
      </section>
      <RunPanel waiting={claims.filter((c) => c.status === "waiting").length} />
      <section className="panel">
        <table className="table queue-table">
          <thead>
            <tr>
              <th scope="col">Claim</th>
              <th scope="col">Summary</th>
              <th scope="col" className="number">
                Claimed
              </th>
              <th scope="col">State</th>
              <th scope="col">Decision</th>
              <th scope="col" className="number">
                Payout
              </th>
              <th scope="col" className="number">
                Time
              </th>
              <th scope="col" className="number">
                Tokens in / out
              </th>
              <th scope="col" className="number">
                Cost
              </th>
              <th scope="col">Matches handler</th>
            </tr>
          </thead>
          <tbody>
            {claims.map((claim) => {
              const result = byClaim.get(claim.claim_id);
              return (
                <tr key={claim.claim_id}>
                  <td className="nowrap">
                    <a className="mono" href={`#/claims/${claim.claim_id}`}>
                      {claim.claim_id}
                    </a>
                  </td>
                  <td>{claim.summary}</td>
                  <td className="number mono">
                    {formatMoney(claim.amount_claimed)}
                  </td>
                  <td>
                    <StatusBadge status={claim.status} />
                  </td>
                  <td>
                    {claim.decision ? DECISION_LABELS[claim.decision] : ""}
                  </td>
                  <td className="number mono">
                    {claim.payout === null ? "" : formatMoney(claim.payout)}
                  </td>
                  <Effort result={result} />
                  <td>
                    <Accuracy result={result} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>
    </>
  );
}
