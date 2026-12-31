import { useEffect, useState, type Dispatch, type SetStateAction } from "react";
import { PageContent } from "./DashboardPages";
import { apiRequest as request, supabase, type Handler } from "./auth";
import type { SyntheticEvent } from "react";
import "./style.css";

export interface Claim {
  claim_id: string;
  summary: string;
  status: string;
  evaluation_id?: string;
  amount_claimed: number;
  story: string;
  items: { description: string; amount: number }[];
  documents: { name: string; content: string }[];
  activity: (ActivityEntry | string)[];
  decision: DecisionRecord | null;
  paid_amount: number | null;
  paid_at?: string | null;
  paid_by?: string | null;
  signed_off_at?: string | null;
  signed_off: boolean;
  sent_back_decisions?: SentBackDecision[];
  evidence_read?: string[];
}

export interface SentBackDecision {
  decision: DecisionRecord;
  note: string;
  sent_back_by: string;
  sent_back_at: string;
}

export interface ActivityEntry {
  kind: string;
  name: string;
  message: string;
  details: Record<string, unknown>;
  sources: { file: string; system: string; owner: string; reviewed: string }[];
}

export interface DecisionRecord {
  decision: string;
  payout: number;
  reason: string;
  section?: string;
  decided_by?: string;
  decided_at?: string;
  manual_version?: string;
  calculation?: { step: string; amount: number }[];
  signed_off_by?: string;
  signed_off_at?: string;
  gateway_refusal?: string;
}

export interface Detail extends Claim {
  policy: {
    plan: string;
    purchased_on: string;
    add_ons: string[];
    travelers: string[];
    trip: {
      destination: string;
      departs_on: string;
      returns_on: string;
      trip_cost: number;
    };
  };
  customer: {
    name: string;
    previous_claims: {
      claim_id: string;
      filed_on: string;
      summary: string;
      outcome: string;
      amount_paid: number;
    }[];
  };
  policy_wording: string;
}

export interface Run {
  run_id: string;
  status: string;
  summary: string;
  stop_reason?: string;
  model_cost?: number;
  work_seconds?: number;
  items: { claim_id: string; description: string; status: string }[];
}

export type Page =
  "claims" | "scoreboard" | "configuration" | "settings" | "improvement";

function pageLabel(page: Page) {
  switch (page) {
    case "claims":
      return "Claims";
    case "scoreboard":
      return "Scoreboard";
    case "configuration":
      return "Configuration";
    case "settings":
      return "Settings";
    case "improvement":
      return "Improvement";
  }
}

function Appearance({
  value,
  onChange,
}: Readonly<{ value: string; onChange: (value: string) => void }>) {
  return (
    <label className="appearance-control">
      Appearance
      <select
        value={value}
        onChange={(event) => {
          onChange(event.target.value);
        }}
      >
        <option value="system">System</option>
        <option value="light">Light</option>
        <option value="dark">Dark</option>
      </select>
    </label>
  );
}

export function App() {
  const [claims, setClaims] = useState<Claim[]>([]);
  const [selected, setSelected] = useState<Detail | null>(null);
  const [run, setRun] = useState<Run | null>(null);
  const [error, setError] = useState("");
  const [handler, setHandler] = useState<Handler | null>(null);
  const [authReady, setAuthReady] = useState(false);
  const [appearance, setAppearance] = useState(
    () => localStorage.getItem("undercover-appearance") ?? "system",
  );
  const [page, setPage] = useState<Page>("claims");
  const loadQueue = async (): Promise<void> => {
    setClaims(await request<Claim[]>("/api/claims"));
  };
  const loadDetail = async (claimId: string): Promise<void> => {
    setSelected(await request<Detail>(`/api/claims/${claimId}`));
  };

  const loadRun = async (): Promise<void> => {
    setRun(await request<Run | null>("/api/runs/current"));
  };

  useEffect(() => {
    let active = true;
    void supabase.auth.getSession().then(async ({ data }) => {
      if (data.session) {
        try {
          const profile = await request<Handler>("/api/auth/me");
          if (active) setHandler(profile);
        } catch {
          await supabase.auth.signOut();
        }
      }
      if (active) setAuthReady(true);
    });
    const { data } = supabase.auth.onAuthStateChange((_event, session) => {
      if (!session) setHandler(null);
    });
    return () => {
      active = false;
      data.subscription.unsubscribe();
    };
  }, []);

  useEffect(() => {
    localStorage.setItem("undercover-appearance", appearance);
    document.documentElement.dataset.theme = appearance;
  }, [appearance]);

  useInitialize(setClaims, setRun, setError, handler !== null);

  const selectedId = selected?.claim_id;
  useLiveUpdates(setClaims, setRun, selectedId, setSelected);

  const act = async (operation: string, body?: object) => {
    if (!selected) return;
    setError("");
    try {
      await request(`/api/claims/${selected.claim_id}/${operation}`, {
        method: "POST",
        body: body ? JSON.stringify(body) : undefined,
      });
      await Promise.all([
        loadQueue(),
        loadDetail(selected.claim_id),
        loadRun(),
      ]);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The request failed.");
    }
  };

  const startDispatch = async (selectedConcurrency: number): Promise<void> => {
    setError("");
    try {
      await request("/api/dispatch", {
        method: "POST",
        body: JSON.stringify({ concurrency: selectedConcurrency }),
      });
      await loadRun();
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Could not start dispatch.",
      );
    }
  };

  if (!authReady) {
    return (
      <main className="shell">
        <p>Checking sign-in…</p>
      </main>
    );
  }
  if (!handler) {
    return <SignIn onSignedIn={setHandler} />;
  }

  return (
    <main className="shell">
      <header className="top">
        <div>
          <p className="eyebrow">UNDERCOVER TRAVEL INSURANCE</p>
          <h1>Claims desk</h1>
          <p>Signed in as {handler.name}</p>
        </div>
        <nav className="header-actions" aria-label="Main navigation">
          {(
            [
              "claims",
              "scoreboard",
              "configuration",
              "settings",
              "improvement",
            ] as const
          ).map((destination) => (
            <button
              className={page === destination ? "pilot" : "secondary"}
              key={destination}
              onClick={() => {
                setPage(destination);
              }}
            >
              {pageLabel(destination)}
            </button>
          ))}
          <button
            className="secondary"
            onClick={() => void supabase.auth.signOut()}
          >
            Sign out
          </button>
          <Appearance value={appearance} onChange={setAppearance} />
        </nav>
      </header>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {/*
      {page === "configuration" ? (
        <Configuration />
      ) : page === "settings" ? (
        <Settings canEdit={handler.can_approve_over_limit} />
      ) : page === "scoreboard" ? (
        <Scoreboard
          onOpenClaim={(claimId) => {
            setPage("claims");
            void loadDetail(claimId);
          }}
        />
      ) : (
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
                  Choose a claim from the queue to review its story, documents
                  and agent activity.
                </p>
              </div>
            )}{" "}
            <section className="panel instructions">
              <p className="eyebrow">CLAIM AGENT INSTRUCTIONS Â· READ ONLY</p>
            </section>
          </section>
        </div>
      )}
      */}
      <PageContent
        page={page}
        handler={handler}
        claims={claims}
        selected={selected}
        run={run}
        setPage={setPage}
        loadDetail={loadDetail}
        act={act}
        startDispatch={startDispatch}
      />
    </main>
  );
}

function useInitialize(
  setClaims: Dispatch<SetStateAction<Claim[]>>,
  setRun: Dispatch<SetStateAction<Run | null>>,
  setError: Dispatch<SetStateAction<string>>,
  enabled: boolean,
) {
  useEffect(() => {
    if (!enabled) return;
    void (async () => {
      try {
        const [queue, currentRun] = await Promise.all([
          request<Claim[]>("/api/claims"),
          request<Run | null>("/api/runs/current"),
        ]);
        setClaims(queue);
        setRun(currentRun);
      } catch {
        setError("Could not connect to the claims service.");
      }
    })();
  }, [enabled, setClaims, setError, setRun]);
}

function SignIn({
  onSignedIn,
}: Readonly<{ onSignedIn: (handler: Handler) => void }>) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    const { error: signInError } = await supabase.auth.signInWithPassword({
      email,
      password,
    });
    if (signInError) {
      setMessage(`Sign-in failed: ${signInError.message}`);
      setBusy(false);
      return;
    }
    try {
      onSignedIn(await request<Handler>("/api/auth/me"));
    } catch {
      await supabase.auth.signOut();
      setMessage("This account is not set up as an UnderCover handler.");
    }
    setBusy(false);
  };
  return (
    <main className="shell">
      <section className="panel sign-in">
        <p className="eyebrow">UNDERCOVER TRAVEL INSURANCE</p>
        <h1>Handler sign-in</h1>
        <form onSubmit={(event) => void submit(event)}>
          <label>
            Email address
            <input
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(event) => {
                setEmail(event.target.value);
              }}
            />
          </label>
          <label>
            Password
            <input
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => {
                setPassword(event.target.value);
              }}
            />
          </label>
          {message && (
            <p role="alert" className="error">
              {message}
            </p>
          )}
          <button type="submit" disabled={busy}>
            {busy ? "Signing in…" : "Sign in"}
          </button>
        </form>
      </section>
    </main>
  );
}

function useLiveUpdates(
  setClaims: Dispatch<SetStateAction<Claim[]>>,
  setRun: Dispatch<SetStateAction<Run | null>>,
  selectedId: string | undefined,
  setSelected: Dispatch<SetStateAction<Detail | null>>,
) {
  useEffect(() => {
    const refreshQueueAndRun = async (): Promise<void> => {
      try {
        const [queue, currentRun] = await Promise.all([
          request<Claim[]>("/api/claims"),
          request<Run | null>("/api/runs/current"),
        ]);
        setClaims(queue);
        setRun(currentRun);
      } catch {
        return;
      }
    };
    const timer = window.setInterval(() => {
      void refreshQueueAndRun();
    }, 1500);
    return () => {
      window.clearInterval(timer);
    };
  }, [setClaims, setRun]);

  useEffect(() => {
    if (!selectedId) return;
    const refreshDetail = async (): Promise<void> => {
      try {
        setSelected(await request<Detail>(`/api/claims/${selectedId}`));
      } catch {
        return;
      }
    };
    const timer = window.setInterval(() => {
      void refreshDetail();
    }, 1500);
    return () => {
      window.clearInterval(timer);
    };
  }, [selectedId, setSelected]);
}
