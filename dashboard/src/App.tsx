import { useCallback, useEffect, useState } from "react";
import type {
  AgentInstructions,
  AgentRun,
  ClaimDetail,
  ClaimStatus,
  ClaimSummary,
  HandlerRecord,
  PolicyWording,
} from "./api";
import {
  checkHealth,
  fetchAgentInstructions,
  fetchClaim,
  fetchClaims,
  fetchCurrentRun,
  fetchHandlers,
  fetchPolicyWording,
  signOffAndPay,
} from "./api";
import { ClaimDetailPanel } from "./components/ClaimDetailPanel";
import { InstructionsPanel } from "./components/InstructionsPanel";
import { QueuePanel, type QueueFilter } from "./components/QueuePanel";
import { RunTodosPanel } from "./components/RunTodosPanel";

type ActiveTab = "queue" | "instructions";

function countByStatus(claims: ClaimSummary[], target: ClaimStatus): number {
  return claims.filter((claim) => claim.status === target).length;
}

function healthBadgeClass(status: string): string {
  if (status === "up") return "health-pill health-up";
  if (status === "down") return "health-pill health-down";
  return "health-pill";
}

function SummaryStrip({ claims }: Readonly<{ claims: ClaimSummary[] }>) {
  const cards: { status: ClaimStatus; label: string }[] = [
    { status: "waiting", label: "Waiting" },
    { status: "in_progress", label: "In progress" },
    { status: "waiting_for_sign_off", label: "Waiting for sign-off" },
    { status: "decided", label: "Decided" },
    { status: "left_for_handler", label: "Left for handler" },
  ];
  return (
    <section className="summary-strip" aria-label="Queue status summary">
      {cards.map((card) => (
        <div key={card.status} className="summary-card">
          <p className="summary-label">{card.label}</p>
          <p className="summary-value mono">
            {countByStatus(claims, card.status)}
          </p>
        </div>
      ))}
    </section>
  );
}

export function App() {
  const [backendStatus, setBackendStatus] = useState("checking");
  const [tab, setTab] = useState<ActiveTab>("queue");
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [claims, setClaims] = useState<ClaimSummary[]>([]);
  const [currentRun, setCurrentRun] = useState<AgentRun | null>(null);
  const [filter, setFilter] = useState<QueueFilter>("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedClaim, setSelectedClaim] = useState<ClaimDetail | null>(null);
  const [handlers, setHandlers] = useState<HandlerRecord[]>([]);
  const [instructions, setInstructions] = useState<AgentInstructions | null>(
    null,
  );
  const [wording, setWording] = useState<PolicyWording | null>(null);
  const [signingOff, setSigningOff] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refreshQueue = useCallback(async (preferredId: string | null) => {
    const [list, run] = await Promise.all([fetchClaims(), fetchCurrentRun()]);
    setClaims(list);
    setCurrentRun(run);
    const nextId = preferredId ?? list.at(0)?.claim_id ?? null;
    if (nextId) {
      setSelectedId(nextId);
      const detail = await fetchClaim(nextId);
      setSelectedClaim(detail);
    }
    setError(null);
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  useEffect(() => {
    void checkHealth().then((ok) => {
      setBackendStatus(ok ? "up" : "down");
    });
    void Promise.all([
      fetchHandlers(),
      fetchAgentInstructions(),
      fetchPolicyWording(),
      fetchClaims(),
      fetchCurrentRun(),
    ])
      .then(async ([handlerList, agentCfg, policyDoc, list, run]) => {
        setHandlers(handlerList);
        setInstructions(agentCfg);
        setWording(policyDoc);
        setClaims(list);
        setCurrentRun(run);
        const firstId = list.at(0)?.claim_id ?? null;
        if (firstId) {
          setSelectedId(firstId);
          setSelectedClaim(await fetchClaim(firstId));
        }
      })
      .catch(() => {
        setError("Could not load claims or configuration from the backend.");
      });
  }, []);

  const isActiveRun =
    currentRun?.status === "in_progress" ||
    claims.some((claim) => claim.status === "in_progress");

  useEffect(() => {
    if (!isActiveRun) return undefined;
    const timer = window.setInterval(() => {
      void refreshQueue(selectedId).catch(() => {
        setError("Could not refresh claims from the backend.");
      });
    }, 2000);
    return () => {
      window.clearInterval(timer);
    };
  }, [isActiveRun, selectedId, refreshQueue]);

  const handleSelectClaim = async (claimId: string) => {
    setSelectedId(claimId);
    try {
      const detail = await fetchClaim(claimId);
      setSelectedClaim(detail);
      setError(null);
    } catch {
      setError(`Could not load claim ${claimId}.`);
    }
  };

  const handleSignOff = async (
    claimId: string,
    handlerId: string,
    amount: number,
  ) => {
    setSigningOff(true);
    try {
      const updated = await signOffAndPay(claimId, handlerId, amount);
      setSelectedClaim(updated);
      const list = await fetchClaims();
      setClaims(list);
      setError(null);
    } catch {
      setError(`Could not complete sign-off for ${claimId}.`);
    } finally {
      setSigningOff(false);
    }
  };

  const healthClass = healthBadgeClass(backendStatus);

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand-block">
          <h1 className="brand-title">UnderCover</h1>
          <p className="brand-tagline serif">
            Travel insurance claims workspace
          </p>
        </div>
        <div className="topbar-actions">
          <span className={healthClass}>Backend: {backendStatus}</span>
          <button
            type="button"
            className="tab-btn"
            aria-pressed={tab === "queue"}
            onClick={() => {
              setTab("queue");
            }}
          >
            Claims queue
          </button>
          <button
            type="button"
            className="tab-btn"
            aria-pressed={tab === "instructions"}
            onClick={() => {
              setTab("instructions");
            }}
          >
            Agent instructions
          </button>
          <button
            type="button"
            className="btn"
            onClick={() => {
              setTheme((prev) => (prev === "light" ? "dark" : "light"));
            }}
          >
            {theme === "light" ? "Dark mode" : "Light mode"}
          </button>
        </div>
      </header>

      {error ? (
        <div role="alert" className="error-banner">
          {error}
        </div>
      ) : null}

      <SummaryStrip claims={claims} />

      {tab === "queue" ? (
        <main>
          <RunTodosPanel
            run={currentRun}
            onSelectClaim={(claimId) => {
              void handleSelectClaim(claimId);
            }}
          />
          <div className="workspace-grid">
            <QueuePanel
              claims={claims}
              filter={filter}
              selectedId={selectedId}
              onFilterChange={setFilter}
              onSelect={(claimId) => {
                void handleSelectClaim(claimId);
              }}
            />
            <ClaimDetailPanel
              claim={selectedClaim}
              handlers={handlers}
              signingOff={signingOff}
              onSignOff={(claimId, handlerId, amount) => {
                void handleSignOff(claimId, handlerId, amount);
              }}
            />
          </div>
        </main>
      ) : (
        <main>
          <InstructionsPanel instructions={instructions} wording={wording} />
        </main>
      )}
    </div>
  );
}
