import { useEffect, useState } from "react";
import { apiRequest as request } from "./auth";

interface Evaluation {
  run_id: string;
  status: string;
  concurrency: number;
  dataset: "queue" | "held_out";
  size: "whole" | "tiny";
  model: string;
  reasoning_effort: string | null;
  metrics: {
    decision_accuracy: number;
    accuracy: number;
    cost_of_mistakes: number;
    grade: number | null;
    judge_cost: number;
    straight_through: number;
    model_cost_per_claim: number;
    time_per_claim: number;
    run_seconds: number;
  };
  claims: {
    claim: { claim_id: string; status: string };
    agent: { decision: string; payout: number; reason: string };
    handler: { decision: string; payout: number; reason: string };
    decision_accuracy: boolean;
    accuracy: boolean;
    mistake_cost: number;
    grade: number | null;
    letter: string | null;
    same_grounds: number | boolean | null;
    same_section: number | boolean | null;
  }[];
}

const money = (amount: number) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(
    amount,
  );

export function Scoreboard({
  onOpenClaim,
}: Readonly<{ onOpenClaim: (id: string) => void }>) {
  const [evaluations, setEvaluations] = useState<Evaluation[]>([]);
  const [selected, setSelected] = useState<Evaluation | null>(null);
  const [dataset, setDataset] = useState<"queue" | "held_out">("queue");
  const [size, setSize] = useState<"whole" | "tiny">("whole");
  const [concurrency, setConcurrency] = useState(3);
  const [error, setError] = useState("");

  const load = async (): Promise<void> => {
    setError("");
    try {
      setEvaluations(await request<Evaluation[]>("/api/evaluations"));
    } catch {
      setError("Could not load evaluations. Try again.");
    }
  };

  useEffect(() => {
    let active = true;
    void request<Evaluation[]>("/api/evaluations")
      .then((data) => {
        if (active) setEvaluations(data);
      })
      .catch(() => {
        if (active) setError("Could not load evaluations. Try again.");
      });
    return () => {
      active = false;
    };
  }, []);

  const start = async (): Promise<void> => {
    setError("");
    try {
      await request("/api/evaluations/start", {
        method: "POST",
        body: JSON.stringify({ dataset, size, concurrency }),
      });
      await load();
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Could not start evaluation.",
      );
    }
  };

  const open = async (id: string): Promise<void> => {
    try {
      setSelected(await request<Evaluation>(`/api/evaluations/${id}`));
    } catch {
      setError("Could not load evaluation details.");
    }
  };

  return (
    <section className="panel scoreboard" aria-label="Scoreboard">
      <p className="eyebrow">MODEL EVALUATIONS</p>
      <h2>Scoreboard</h2>
      {error && (
        <div role="alert" className="error-state">
          <p className="error">{error}</p>
          <button className="secondary" onClick={() => void load()}>
            Retry loading evaluations
          </button>
        </div>
      )}
      <div className="evaluation-controls">
        <label>
          Set
          <select
            value={dataset}
            onChange={(event) => {
              setDataset(
                event.target.value === "held_out" ? "held_out" : "queue",
              );
            }}
          >
            <option value="queue">Evaluation set</option>
            <option value="held_out">Held-out set</option>
          </select>
        </label>
        <label>
          Claims
          <select
            value={size}
            onChange={(event) => {
              setSize(event.target.value === "tiny" ? "tiny" : "whole");
            }}
          >
            <option value="whole">Whole</option>
            <option value="tiny">Tiny</option>
          </select>
        </label>
        <label>
          Claim agents at once
          <input
            type="number"
            min={1}
            max={25}
            value={concurrency}
            onChange={(event) => {
              setConcurrency(
                Math.max(1, Math.min(25, Number(event.target.value))),
              );
            }}
          />
        </label>
        <button
          onClick={() => {
            void start();
          }}
        >
          Start evaluation
        </button>
      </div>
      <ol className="evaluation-list">
        {evaluations.map((evaluation) => (
          <li key={evaluation.run_id}>
            <button
              className="secondary"
              onClick={() => {
                void open(evaluation.run_id);
              }}
            >
              {evaluation.dataset} · {evaluation.size} · N=
              {evaluation.concurrency} · {evaluation.status}
            </button>
          </li>
        ))}
      </ol>
      {selected && (
        <>
          <h3>
            {selected.dataset} · {selected.size}
          </h3>
          <p>
            {selected.model} · reasoning {selected.reasoning_effort ?? "none"}
          </p>
          <MetricList metrics={selected.metrics} />
          <ol className="evaluation-claims">
            {selected.claims.map((comparison) => (
              <li
                key={comparison.claim.claim_id}
                className={comparison.accuracy ? "" : "evaluation-miss"}
              >
                <strong>{comparison.claim.claim_id}</strong>
                <span>
                  Agent: {comparison.agent.decision}{" "}
                  {money(comparison.agent.payout)}
                </span>
                <span>
                  Handler: {comparison.handler.decision}{" "}
                  {money(comparison.handler.payout)}
                </span>
                <span>
                  Explanation grade: {comparison.letter ?? "Not graded"}
                  {comparison.grade == null
                    ? ""
                    : ` (${comparison.grade.toFixed(2)}/3)`}
                </span>
                <span>Same grounds: {yesNo(comparison.same_grounds)}</span>
                <span>Same section: {yesNo(comparison.same_section)}</span>
                <button
                  className="secondary"
                  onClick={() => {
                    onOpenClaim(comparison.claim.claim_id);
                  }}
                >
                  Open claim
                </button>
              </li>
            ))}
          </ol>
        </>
      )}
    </section>
  );
}

function MetricList({ metrics }: Readonly<{ metrics: Evaluation["metrics"] }>) {
  return (
    <ul className="evaluation-metrics">
      <li>
        Decision accuracy{" "}
        <span>{(metrics.decision_accuracy * 100).toFixed(1)}%</span>
      </li>
      <li>
        Accuracy within $1 <span>{(metrics.accuracy * 100).toFixed(1)}%</span>
      </li>
      <li>
        Cost of mistakes <span>{money(metrics.cost_of_mistakes)}</span>
      </li>
      <li>
        Average explanation grade{" "}
        <span>
          {metrics.grade === null
            ? "Not graded"
            : `${metrics.grade.toFixed(2)} / 3`}
        </span>
      </li>
      <li>
        Judge cost <span>{money(metrics.judge_cost)}</span>
      </li>
      <li>
        Straight-through rate{" "}
        <span>{(metrics.straight_through * 100).toFixed(1)}%</span>
      </li>
      <li>
        Model cost per claim <span>{money(metrics.model_cost_per_claim)}</span>
      </li>
      <li>
        Time per claim <span>{metrics.time_per_claim.toFixed(1)} seconds</span>
      </li>
      <li>
        Whole run <span>{metrics.run_seconds.toFixed(1)} seconds</span>
      </li>
    </ul>
  );
}

type BooleanMeasure = number | boolean | null;

function yesNo(value: BooleanMeasure): string {
  if (value === null) return "Not graded";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  return value >= 0.5 ? "Yes" : "No";
}
