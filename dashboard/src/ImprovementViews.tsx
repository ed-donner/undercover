import type {
  Action,
  CurrentConfiguration,
  ImprovementRound,
  Proposal,
  RecipeData,
  RecipeVersion,
  Review,
  Scores,
} from "./Improvement";
import { Chart, Diff } from "./ImprovementVisuals";
import {
  configurationTextDiff,
  formatMoney,
  formatNumber,
  formatPercent,
  formatSeconds,
} from "./improvementFormatting";

export function LatestRound({
  round,
  configuration,
  canReview,
  onAction,
}: Readonly<{
  round: ImprovementRound;
  configuration: CurrentConfiguration | null;
  canReview: boolean;
  onAction: (action: Action) => void;
}>) {
  const waiting = ["awaiting_approval", "awaiting_recipe_approval"].includes(
    round.status,
  );
  const open = !["complete", "stopped", "failed"].includes(round.status);
  return (
    <div className="improvement-layout">
      <section className="round-main" aria-label="Latest improvement round">
        <RoundHeader round={round} />
        <Progress stage={round.stage} />
        {round.error && (
          <p role="alert" className="error">
            {round.error}
          </p>
        )}
        {round.stop_reason && <p>{round.stop_reason}</p>}
        {waiting && round.proposal && (
          <ProposalReview
            proposal={round.proposal}
            configuration={configuration}
            canReview={canReview}
            onDecision={(decision) => {
              onAction({ type: "decision", roundId: round.round_id, decision });
            }}
          />
        )}
        {round.verdict_reached && <Verdict round={round} />}
        {round.history && round.history.length > 0 && (
          <ReviewHistory history={round.history} />
        )}
        {canReview && open && (
          <div className="actions">
            <button
              className="secondary"
              onClick={() => {
                onAction({ type: "stop", roundId: round.round_id });
              }}
            >
              Stop round
            </button>
          </div>
        )}
      </section>
      <aside className="round-side">
        <Chart before={round.held_out_before} after={round.held_out_after} />
        <section className="subpanel">
          <h3>Round spend</h3>
          <p className="metric-value">${(round.cost ?? 0).toFixed(4)}</p>
          <p className="round-meta">
            Includes improver, evaluation agent and judge costs.
          </p>
        </section>
      </aside>
    </div>
  );
}

function RoundHeader({ round }: Readonly<{ round: ImprovementRound }>) {
  return (
    <>
      <div className="round-title">
        <div>
          <p className="eyebrow">LATEST ROUND · {round.round_id.slice(0, 8)}</p>
          <h3>Round started by {round.started_by}</h3>
        </div>
        <span className={`status status-${statusTone(round.status)}`}>
          {round.status.replaceAll("_", " ")}
        </span>
      </div>
      <p className="round-meta">
        {new Date(round.created_at).toLocaleString()} · configuration v
        {String(round.configuration_version)} · recipe v
        {String(round.recipe_version)}
      </p>
    </>
  );
}

function ReviewHistory({ history }: Readonly<{ history: Review[] }>) {
  return (
    <section aria-label="Round review history">
      <h3>Review history</h3>
      <ol className="review-history">
        {history.map((entry, index) => (
          <li key={`${entry.at ?? "history"}-${String(index)}`}>
            <strong>{reviewLabel(entry.type)}</strong>
            {entry.handler && ` by ${entry.handler}`}
            {entry.reason && <p>{entry.reason}</p>}
          </li>
        ))}
      </ol>
    </section>
  );
}

function reviewLabel(type: string): string {
  if (type === "approve") return "Approved";
  if (type === "reject") return "Rejected";
  return "Stopped";
}

export function RecipeHistory({
  recipes,
  selectedVersion,
  onSelectVersion,
}: Readonly<{
  recipes: RecipeData | null;
  selectedVersion: number | null;
  onSelectVersion: (version: number) => void;
}>) {
  const selected = recipes?.versions.find(
    (version) => version.version === selectedVersion,
  );
  return (
    <section className="panel">
      <p className="eyebrow">VERSION HISTORY</p>
      <h2>Improver recipes</h2>
      {!recipes && <p className="state-message">Loading recipe versions…</p>}
      {recipes?.versions.length === 0 && (
        <p className="empty-state">No recipe versions have been saved.</p>
      )}
      {recipes && recipes.versions.length > 0 && (
        <div className="recipe-history">
          <label>
            Version
            <select
              value={selectedVersion ?? recipes.current_version}
              onChange={(event) => {
                onSelectVersion(Number(event.target.value));
              }}
            >
              {[...recipes.versions].reverse().map((version) => (
                <option key={version.version} value={version.version}>
                  Recipe v{String(version.version)}
                  {version.version === recipes.current_version
                    ? " · current"
                    : ""}
                </option>
              ))}
            </select>
          </label>
          {selected && <RecipeDetail recipe={selected} />}
        </div>
      )}
    </section>
  );
}

function RecipeDetail({ recipe }: Readonly<{ recipe: RecipeVersion }>) {
  return (
    <div className="recipe-detail">
      <p>
        {recipe.reason} · approved by {recipe.approved_by}
      </p>
      <h3>Changes from previous recipe</h3>
      <Diff text={recipe.diff || "Initial recipe version."} />
      <details>
        <summary>Read this recipe</summary>
        <pre>{recipe.recipe}</pre>
      </details>
    </div>
  );
}

export function RoundHistory({
  rounds,
}: Readonly<{ rounds: ImprovementRound[] }>) {
  return (
    <section className="panel">
      <p className="eyebrow">ROUND HISTORY</p>
      <h2>Previous rounds</h2>
      {rounds.length === 0 ? (
        <p className="empty-state">
          Completed and active rounds will appear here as work progresses.
        </p>
      ) : (
        <RoundTable rounds={rounds} />
      )}
    </section>
  );
}

function RoundTable({ rounds }: Readonly<{ rounds: ImprovementRound[] }>) {
  return (
    <div className="history-table-wrap">
      <table className="history-table">
        <thead>
          <tr>
            <th>Started</th>
            <th>Status</th>
            <th>Configuration</th>
            <th>Verdict</th>
            <th className="numeric">Spend</th>
          </tr>
        </thead>
        <tbody>
          {rounds.map((round) => (
            <tr key={round.round_id}>
              <td>{new Date(round.created_at).toLocaleString()}</td>
              <td>
                <span className={`status status-${statusTone(round.status)}`}>
                  {round.status.replaceAll("_", " ")}
                </span>
              </td>
              <td>
                v{String(round.configuration_version)}
                {round.tried_version
                  ? ` → v${String(round.tried_version)}`
                  : ""}
              </td>
              <td>{verdictLabel(round)}</td>
              <td className="numeric">${(round.cost ?? 0).toFixed(4)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function verdictLabel(round: ImprovementRound): string {
  if (!round.verdict_reached) return "No verdict";
  return round.kept ? "Kept" : "Rolled back";
}

function statusTone(status: string): string {
  if (
    ["complete", "awaiting_approval", "awaiting_recipe_approval"].includes(
      status,
    )
  )
    return "good";
  if (["failed", "stopped"].includes(status)) return "warn";
  return "working";
}

function Progress({ stage }: Readonly<{ stage?: string }>) {
  const labels: Record<string, string> = {
    baseline: "Measuring the current version",
    proposal: "Waiting for handler review",
    proposal_approved: "Testing the approved configuration",
    evaluating: "Running candidate evaluations",
    recipe_approved: "Saving the approved recipe",
    complete: "Round complete",
  };
  return (
    <div className="progress-state" aria-live="polite">
      <span className="progress-dot" />
      <span>{labels[stage ?? ""] ?? "Preparing improvement round"}</span>
    </div>
  );
}

function ProposalReview({
  proposal,
  configuration,
  canReview,
  onDecision,
}: Readonly<{
  proposal: Proposal;
  configuration: CurrentConfiguration | null;
  canReview: boolean;
  onDecision: (decision: "approve" | "reject") => void;
}>) {
  const recipeProposal = proposal.type === "propose_recipe";
  return (
    <section className="proposal-card">
      <p className="eyebrow">HANDLER REVIEW REQUIRED</p>
      <h3>{recipeProposal ? "Recipe proposal" : "Configuration proposal"}</h3>
      {recipeProposal ? (
        <Diff text={proposal.recipe ?? "No recipe supplied."} />
      ) : (
        <ConfigurationProposal
          proposal={proposal}
          configuration={configuration}
        />
      )}
      <p>{proposal.reason}</p>
      {canReview ? (
        <div className="actions">
          <button
            onClick={() => {
              onDecision("approve");
            }}
          >
            Review approval
          </button>
          <button
            className="secondary"
            onClick={() => {
              onDecision("reject");
            }}
          >
            Review rejection
          </button>
        </div>
      ) : (
        <p className="permission-note">
          Only a senior handler can approve or reject this proposal.
        </p>
      )}
    </section>
  );
}

function ConfigurationProposal({
  proposal,
  configuration,
}: Readonly<{
  proposal: Proposal;
  configuration: CurrentConfiguration | null;
}>) {
  const instructionDiff = configuration
    ? configurationTextDiff(
        configuration.instructions,
        proposal.instructions ?? "",
        configuration.version,
      )
    : "The current configuration is not available for comparison.";
  return (
    <dl className="proposal-details">
      {configuration && (
        <div>
          <dt>Current version</dt>
          <dd>
            v{String(configuration.version)} · {configuration.model} ·{" "}
            {configuration.reasoning_effort}
          </dd>
        </div>
      )}
      <div>
        <dt>Model</dt>
        <dd>{proposal.model}</dd>
      </div>
      <div>
        <dt>Reasoning effort</dt>
        <dd>{proposal.reasoning_effort}</dd>
      </div>
      <div>
        <dt>Proposed instructions diff</dt>
        <dd>
          <Diff text={instructionDiff} />
        </dd>
      </div>
    </dl>
  );
}

function Verdict({ round }: Readonly<{ round: ImprovementRound }>) {
  const version =
    round.tried_version == null ? "under test" : String(round.tried_version);
  const title = round.kept
    ? `Version ${version} kept`
    : `Version ${version} rolled back`;
  const status = round.kept ? "Kept" : "Rolled back";
  return (
    <section className="verdict-card">
      <div className="round-title">
        <h3>{title}</h3>
        <span
          className={`status ${round.kept ? "status-good" : "status-warn"}`}
        >
          {status}
        </span>
      </div>
      <p>{round.reason}</p>
      <div className="score-comparison">
        <ScoreSummary title="Before · held-out" score={round.held_out_before} />
        <ScoreSummary title="After · held-out" score={round.held_out_after} />
      </div>
    </section>
  );
}

function ScoreSummary({
  title,
  score,
}: Readonly<{ title: string; score?: Scores | null }>) {
  return (
    <div>
      <h4>{title}</h4>
      {score ? (
        <ScoreMetrics score={score} />
      ) : (
        <p>Score unavailable for this trial.</p>
      )}
    </div>
  );
}

function ScoreMetrics({ score }: Readonly<{ score: Scores }>) {
  return (
    <dl className="compact-metrics">
      <div>
        <dt>Accuracy</dt>
        <dd>{formatPercent(score.accuracy)}</dd>
      </div>
      <div>
        <dt>Grade</dt>
        <dd>{formatNumber(score.grade)}</dd>
      </div>
      <div>
        <dt>Cost / claim</dt>
        <dd>{formatMoney(score.cost_per_claim)}</dd>
      </div>
      <div>
        <dt>Time / claim</dt>
        <dd>{formatSeconds(score.seconds_per_claim)}</dd>
      </div>
    </dl>
  );
}
