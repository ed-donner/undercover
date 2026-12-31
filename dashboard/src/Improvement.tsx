import { useCallback, useEffect, useRef, useState } from "react";
import { apiRequest as request, type Handler } from "./auth";
import { ImprovementDialog } from "./ImprovementDialog";
import { LatestRound, RecipeHistory, RoundHistory } from "./ImprovementViews";

export interface Scores {
  accuracy?: number | null;
  grade?: number | null;
  cost_per_claim?: number | null;
  seconds_per_claim?: number | null;
}

export interface Proposal {
  type: string;
  instructions?: string;
  model?: string;
  reasoning_effort?: string;
  recipe?: string;
  reason?: string;
}

export interface Review {
  type: string;
  reason?: string;
  handler?: string;
  at?: string;
}

export interface ImprovementRound {
  round_id: string;
  status: string;
  stage?: string;
  created_at: string;
  started_by: string;
  configuration_version: number;
  recipe_version: number;
  recipe_version_proposed?: number;
  tried_version?: number;
  proposal?: Proposal | null;
  verdict_reached?: boolean;
  kept?: boolean;
  reason?: string;
  held_out_before?: Scores | null;
  held_out_after?: Scores | null;
  cost?: number;
  stop_reason?: string;
  error?: string;
  history?: Review[];
}

export interface RecipeVersion {
  version: number;
  recipe: string;
  reason: string;
  approved_by: string;
  diff: string;
}

export interface RecipeData {
  current_version: number;
  versions: RecipeVersion[];
}

export interface CurrentConfiguration {
  version: number;
  instructions: string;
  model: string;
  reasoning_effort: string;
}

export type Action =
  | { type: "start" }
  | { type: "stop"; roundId: string }
  | { type: "decision"; roundId: string; decision: "approve" | "reject" };

export function Improvement({ handler }: Readonly<{ handler: Handler }>) {
  const [rounds, setRounds] = useState<ImprovementRound[]>([]);
  const [recipes, setRecipes] = useState<RecipeData | null>(null);
  const [configuration, setConfiguration] =
    useState<CurrentConfiguration | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [action, setAction] = useState<Action | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [selectedRecipe, setSelectedRecipe] = useState<number | null>(null);
  const observedRecipeVersion = useRef<number | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [roundResult, recipeResult, configurationResult] =
        await Promise.all([
          request<ImprovementRound[]>("/api/improvements"),
          request<RecipeData>("/api/recipes"),
          request<CurrentConfiguration>("/api/configuration/current"),
        ]);
      setRounds(roundResult);
      setRecipes(recipeResult);
      setConfiguration(configurationResult);
      const priorVersion = observedRecipeVersion.current;
      observedRecipeVersion.current = recipeResult.current_version;
      setSelectedRecipe((current) => {
        if (current === null) return recipeResult.current_version;
        if (
          current === priorVersion &&
          priorVersion !== recipeResult.current_version
        ) {
          return recipeResult.current_version;
        }
        return current;
      });
      setError("");
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Could not load improvement history.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const initial = window.setTimeout(() => {
      void refresh();
    }, 0);
    const timer = window.setInterval(() => {
      void refresh();
    }, 1500);
    return () => {
      window.clearTimeout(initial);
      window.clearInterval(timer);
    };
  }, [refresh]);

  const submit = async () => {
    if (!action) return;
    setBusy(true);
    setError("");
    try {
      await submitRequest(action, reason);
      setAction(null);
      setReason("");
      await refresh();
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "The action could not be completed.",
      );
    } finally {
      setBusy(false);
    }
  };

  const latest = rounds.at(0);
  const canStart = handler.can_approve_over_limit && !roundIsOpen(latest);
  return (
    <div className="improvement-page">
      <section className="panel">
        <div className="section-head">
          <div>
            <p className="eyebrow">AGENT LEARNING WORKFLOW</p>
            <h2>Improvement</h2>
            <p className="page-intro">
              Review measured configuration changes, proposals and round spend.
            </p>
          </div>
          {canStart && (
            <button
              onClick={() => {
                setAction({ type: "start" });
              }}
            >
              Start improvement round
            </button>
          )}
        </div>
        {!handler.can_approve_over_limit && (
          <p className="permission-note">
            Only a senior handler can start or stop rounds and review proposals.
            You can still inspect round history.
          </p>
        )}
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        {loading && (
          <p className="state-message">Loading improvement history…</p>
        )}
        {!loading && rounds.length === 0 && <NoRounds />}
        {latest && (
          <LatestRound
            round={latest}
            configuration={configuration}
            canReview={handler.can_approve_over_limit}
            onAction={setAction}
          />
        )}
      </section>
      <RecipeHistory
        recipes={recipes}
        selectedVersion={selectedRecipe}
        onSelectVersion={setSelectedRecipe}
      />
      <RoundHistory rounds={rounds.slice(1)} />
      {action && (
        <ImprovementDialog
          action={action}
          reason={reason}
          setReason={setReason}
          busy={busy}
          onConfirm={() => {
            void submit();
          }}
          onCancel={() => {
            setAction(null);
            setReason("");
          }}
        />
      )}
    </div>
  );
}

function NoRounds() {
  return (
    <div className="empty-state">
      <h3>No improvement rounds yet</h3>
      <p>
        Start a round to establish the current baseline and review a measured
        proposal.
      </p>
    </div>
  );
}

function roundIsOpen(round?: ImprovementRound): boolean {
  if (!round) return false;
  return !["complete", "stopped", "failed"].includes(round.status);
}

async function submitRequest(action: Action, reason: string): Promise<void> {
  if (action.type === "start") {
    await request("/api/improvements/start", { method: "POST" });
  } else if (action.type === "stop") {
    await request(`/api/improvements/${action.roundId}/stop`, {
      method: "POST",
    });
  } else {
    await request(`/api/improvements/${action.roundId}/decision`, {
      method: "POST",
      body: JSON.stringify({
        decision: action.decision,
        reason: reason.trim(),
      }),
    });
  }
}
