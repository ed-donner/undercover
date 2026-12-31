import { useEffect, useState, type SyntheticEvent } from "react";
import { apiRequest as request } from "./auth";

interface SettingsData {
  approval_limit: number;
  objectives: { accuracy: number; grade: number };
  noise: Record<string, number>;
  tolerance: Record<string, number>;
  round_spend_limit: number;
  evaluation_concurrency: number;
  changed_by: string;
  changed_at: string;
  models_allowed: Record<
    string,
    {
      reasoning_efforts: string[];
      input_price_per_million: number;
      output_price_per_million: number;
    }
  >;
}

export function Settings({ canEdit }: Readonly<{ canEdit: boolean }>) {
  const [draft, setDraft] = useState<SettingsData | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const load = async () => {
    const result = await request<SettingsData>("/api/settings");
    setDraft(result);
  };
  useEffect(() => {
    let active = true;
    void request<SettingsData>("/api/settings")
      .then((result) => {
        if (active) setDraft(result);
      })
      .catch(() => {
        if (active) setError("Could not load settings. Try again.");
      });
    return () => {
      active = false;
    };
  }, []);

  const updateValue = (change: (current: SettingsData) => SettingsData) => {
    setDraft((current) => current && change(current));
  };
  const save = (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    setConfirm(true);
  };
  const confirmSave = async () => {
    if (!draft) return;
    setSaving(true);
    setError("");
    try {
      const body = {
        approval_limit: draft.approval_limit,
        objectives: draft.objectives,
        noise: draft.noise,
        tolerance: draft.tolerance,
        round_spend_limit: draft.round_spend_limit,
        evaluation_concurrency: draft.evaluation_concurrency,
      };
      await request<SettingsData>("/api/settings", {
        method: "PUT",
        body: JSON.stringify(body),
      });
      setConfirm(false);
      await load();
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Could not save settings.",
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="panel settings" aria-label="Platform settings">
      <SettingsHeading />
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {!draft && !error && <p>Loading settings…</p>}
      {draft && (
        <>
          <SettingsPermission canEdit={canEdit} />
          <form
            onSubmit={(event) => {
              save(event);
            }}
          >
            <fieldset disabled={!canEdit}>
              <label>
                Approval limit ($)
                <input
                  type="number"
                  min="1"
                  step="1"
                  value={draft.approval_limit}
                  onChange={(event) => {
                    updateValue((current) => ({
                      ...current,
                      approval_limit: Number(event.target.value),
                    }));
                  }}
                />
              </label>
              <ObjectivesFields
                objectives={draft.objectives}
                onChange={(key, value) => {
                  updateValue((current) => ({
                    ...current,
                    objectives: { ...current.objectives, [key]: value },
                  }));
                }}
              />
              <Thresholds
                title="Noise"
                values={draft.noise}
                onChange={(key, value) => {
                  updateValue((current) => ({
                    ...current,
                    noise: { ...current.noise, [key]: value },
                  }));
                }}
              />
              <Thresholds
                title="Tolerance"
                values={draft.tolerance}
                onChange={(key, value) => {
                  updateValue((current) => ({
                    ...current,
                    tolerance: { ...current.tolerance, [key]: value },
                  }));
                }}
              />
              <label>
                Round spending limit ($)
                <input
                  type="number"
                  min="0.01"
                  step="0.01"
                  value={draft.round_spend_limit}
                  onChange={(event) => {
                    updateValue((current) => ({
                      ...current,
                      round_spend_limit: Number(event.target.value),
                    }));
                  }}
                />
              </label>
              <label>
                Claim agents at once
                <input
                  type="number"
                  min="1"
                  max="25"
                  step="1"
                  value={draft.evaluation_concurrency}
                  onChange={(event) => {
                    updateValue((current) => ({
                      ...current,
                      evaluation_concurrency: Number(event.target.value),
                    }));
                  }}
                />
              </label>
            </fieldset>
            {canEdit && <button type="submit">Review settings change</button>}
          </form>
          <SettingsAudit
            changedBy={draft.changed_by}
            changedAt={draft.changed_at}
          />
          <h3>Allowed claim-agent models</h3>
          <ul>
            {Object.entries(draft.models_allowed).map(([model, details]) => (
              <li key={model}>
                <strong>{model}</strong>: {details.reasoning_efforts.join(", ")}{" "}
                · ${details.input_price_per_million.toFixed(2)} in / $
                {details.output_price_per_million.toFixed(2)} out per million
                tokens
              </li>
            ))}
          </ul>
        </>
      )}
      <SettingsConfirmation
        open={confirm}
        saving={saving}
        onConfirm={confirmSave}
        onCancel={() => {
          setConfirm(false);
        }}
      />
    </section>
  );
}

function SettingsConfirmation({
  open,
  saving,
  onConfirm,
  onCancel,
}: Readonly<{
  open: boolean;
  saving: boolean;
  onConfirm: () => Promise<void>;
  onCancel: () => void;
}>) {
  if (!open) return null;
  return (
    <div className="confirm-backdrop">
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="settings-confirm-title"
        className="panel confirm-dialog"
      >
        <h3 id="settings-confirm-title">Save platform settings?</h3>
        <p>
          The approval limit and improvement targets will change for future
          work.
        </p>
        <button
          disabled={saving}
          onClick={() => {
            void onConfirm();
          }}
        >
          {saving ? "Saving…" : "Confirm change"}
        </button>
        <button className="secondary" disabled={saving} onClick={onCancel}>
          Cancel
        </button>
      </section>
    </div>
  );
}

function SettingsHeading() {
  return (
    <>
      <p className="eyebrow">CLAIMS PLATFORM</p>
      <h2>Settings</h2>
    </>
  );
}

function ObjectivesFields({
  objectives,
  onChange,
}: Readonly<{
  objectives: SettingsData["objectives"];
  onChange: (key: "accuracy" | "grade", value: number) => void;
}>) {
  return (
    <>
      <h3>Held-out objectives</h3>
      <label>
        Minimum accuracy
        <input
          type="number"
          min="0"
          max="1"
          step="0.01"
          value={objectives.accuracy}
          onChange={(event) => {
            onChange("accuracy", Number(event.target.value));
          }}
        />
      </label>
      <label>
        Minimum grade
        <input
          type="number"
          min="0"
          max="3"
          step="0.01"
          value={objectives.grade}
          onChange={(event) => {
            onChange("grade", Number(event.target.value));
          }}
        />
      </label>
    </>
  );
}

function SettingsPermission({ canEdit }: Readonly<{ canEdit: boolean }>) {
  if (canEdit) return null;
  return (
    <p>
      Only a senior handler can change settings. You can still review the
      current values.
    </p>
  );
}

function SettingsAudit({
  changedBy,
  changedAt,
}: Readonly<{ changedBy: string; changedAt: string }>) {
  return (
    <p>
      Last changed by {changedBy} at {new Date(changedAt).toLocaleString()}
    </p>
  );
}

function Thresholds({
  title,
  values,
  onChange,
}: Readonly<{
  title: string;
  values: Record<string, number>;
  onChange: (key: string, value: number) => void;
}>) {
  return (
    <fieldset>
      <legend>{title}</legend>
      {Object.entries(values).map(([key, value]) => (
        <label key={key}>
          {key.replaceAll("_", " ")}
          <input
            type="number"
            min="0"
            step="0.01"
            value={value}
            onChange={(event) => {
              onChange(key, Number(event.target.value));
            }}
          />
        </label>
      ))}
    </fieldset>
  );
}
