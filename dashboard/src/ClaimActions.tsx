import { useState } from "react";
import { loadHandlers, pay, signOff } from "./api";
import type { ClaimDetail } from "./api";
import { useResource } from "./useResource";

interface SignOffFormProps {
  busy: boolean;
  onSignOff: (handlerId: string) => void;
}

function SignOffForm({ busy, onSignOff }: Readonly<SignOffFormProps>) {
  const [handler, setHandler] = useState("");
  const { value, error } = useResource(loadHandlers);
  const eligible = value?.filter((item) => item.can_approve_over_limit);

  if (error)
    return (
      <p className="notice" role="alert">
        Could not load handlers. {error}
      </p>
    );
  if (!eligible) return <p role="status">Loading handlers…</p>;
  if (eligible.length === 0)
    return <p>No handlers are eligible to sign off.</p>;

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        onSignOff(handler);
      }}
      className="claim-actions"
    >
      <label htmlFor="handler">Handler</label>
      <select
        id="handler"
        value={handler}
        onChange={(event) => {
          setHandler(event.target.value);
        }}
        disabled={busy}
        required
      >
        <option value="">Select a handler</option>
        {eligible.map((person) => (
          <option key={person.handler_id} value={person.handler_id}>
            {person.name}
          </option>
        ))}
      </select>
      <button type="submit" disabled={busy || !handler}>
        {busy ? "Recording sign-off…" : "Sign off and pay"}
      </button>
    </form>
  );
}

export function ClaimActions({
  claim,
  reload,
}: Readonly<{ claim: ClaimDetail; reload: () => void }>) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const decision = claim.decision;
  if (decision?.outcome !== "approve" || claim.payment) return null;

  const submit = async (handlerId?: string) => {
    setBusy(true);
    setError(undefined);
    let operation = "payment";
    try {
      if (handlerId) {
        operation = "sign-off";
        await signOff(claim.claim_id, handlerId);
        operation = "payment";
      }
      await pay(claim.claim_id, decision.payout_cents);
    } catch (cause) {
      const details =
        cause instanceof Error ? cause.message : "Request failed.";
      setError(`Could not record ${operation}. ${details}`);
    } finally {
      setBusy(false);
      reload();
    }
  };

  return (
    <>
      {claim.status === "waiting_for_sign_off" && (
        <SignOffForm
          busy={busy}
          onSignOff={(handler) => {
            void submit(handler);
          }}
        />
      )}
      {claim.status === "decided" && (
        <button
          type="button"
          disabled={busy}
          onClick={() => {
            void submit();
          }}
        >
          {busy ? "Recording payment…" : "Retry simulated payment"}
        </button>
      )}
      {error && (
        <p className="notice action-error" role="alert">
          {error}
        </p>
      )}
    </>
  );
}
