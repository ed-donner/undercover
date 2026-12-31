import { useEffect, useState } from "react";
import { apiRequest as request } from "./auth";

interface Version {
  version: number;
  instructions: string;
  model: string;
  reasoning_effort: string;
  reason: string;
  proposed_by: string;
  approved_by: string;
  held_out_scores: { accuracy: number; grade: number | null }[];
  diff: string;
}

interface ConfigurationData {
  current_version: number;
  versions: Version[];
}

export function Configuration() {
  const [data, setData] = useState<ConfigurationData | null>(null);
  const [selectedVersion, setSelectedVersion] = useState<number | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    void request<ConfigurationData>("/api/configuration")
      .then((result) => {
        if (active) {
          setData(result);
          setSelectedVersion(result.current_version);
        }
      })
      .catch(() => {
        if (active) setError("Could not load agent configuration. Try again.");
      });
    return () => {
      active = false;
    };
  }, []);

  const selected = data?.versions.find(
    (version) => version.version === selectedVersion,
  );
  return (
    <section className="panel configuration" aria-label="Agent configuration">
      <p className="eyebrow">VERSIONED CLAIM AGENT</p>
      <h2>Configuration</h2>
      {error && (
        <div role="alert" className="error-state">
          <p className="error">{error}</p>
          <button
            className="secondary"
            onClick={() => {
              setError("");
              void request<ConfigurationData>("/api/configuration")
                .then((result) => {
                  setData(result);
                  setSelectedVersion(result.current_version);
                })
                .catch(() => {
                  setError("Could not load agent configuration. Try again.");
                });
            }}
          >
            Retry loading configuration
          </button>
        </div>
      )}
      {!data && !error && <p>Loading configuration…</p>}
      {data && (
        <>
          <p>
            Current version: <strong>{data.current_version}</strong>
          </p>
          <label>
            Version
            <select
              value={selectedVersion ?? data.current_version}
              onChange={(event) => {
                setSelectedVersion(Number(event.target.value));
              }}
            >
              {data.versions.map((version) => (
                <option key={version.version} value={version.version}>
                  Version {version.version}
                </option>
              ))}
            </select>
          </label>
          {selected && (
            <>
              <dl className="version-details">
                <div>
                  <dt>Model</dt>
                  <dd>{selected.model}</dd>
                </div>
                <div>
                  <dt>Reasoning effort</dt>
                  <dd>{selected.reasoning_effort}</dd>
                </div>
                <div>
                  <dt>Reason</dt>
                  <dd>{selected.reason}</dd>
                </div>
                <div>
                  <dt>Proposed by</dt>
                  <dd>{selected.proposed_by}</dd>
                </div>
                <div>
                  <dt>Approved by</dt>
                  <dd>{selected.approved_by}</dd>
                </div>
              </dl>
              <h3>Held-out scores</h3>
              {selected.held_out_scores.length ? (
                <ul>
                  {selected.held_out_scores.map((score, index) => (
                    <li key={`${String(selected.version)}-${String(index)}`}>
                      Accuracy {(score.accuracy * 100).toFixed(1)}%; grade{" "}
                      {score.grade === null
                        ? "Not graded"
                        : score.grade.toFixed(2)}
                    </li>
                  ))}
                </ul>
              ) : (
                <p>No whole-set held-out evaluations yet.</p>
              )}
              <h3>Instructions</h3>
              <pre>{selected.instructions}</pre>
              <h3>Change from previous version</h3>
              <pre className="diff">
                {selected.diff || "No previous version."}
              </pre>
            </>
          )}
        </>
      )}
    </section>
  );
}
