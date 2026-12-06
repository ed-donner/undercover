import { useEffect, useState } from "react";
import { api, type Handler } from "../api";
import { money } from "../format";

interface Props {
  claimId: string;
  payout: number;
  onSignedOff: () => void;
}

export function SignOffForm({ claimId, payout, onSignedOff }: Readonly<Props>) {
  const [handlers, setHandlers] = useState<Handler[]>([]);
  const [handlerId, setHandlerId] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api
      .handlers()
      .then((all) => {
        setHandlers(all.filter((h) => h.can_approve_over_limit));
      })
      .catch(() => {
        setError("The handlers could not be loaded.");
      });
  }, []);

  async function submit() {
    setBusy(true);
    setError("");
    try {
      await api.signOff(claimId, handlerId);
      onSignedOff();
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      className="sign-off"
      onSubmit={(event) => {
        event.preventDefault();
        void submit();
      }}
    >
      <h3>Sign off the payment of {money(payout)}</h3>
      <label htmlFor="handler">Handler</label>
      <select
        id="handler"
        value={handlerId}
        onChange={(event) => {
          setHandlerId(event.target.value);
        }}
      >
        <option value="">Choose a handler</option>
        {handlers.map((h) => (
          <option key={h.handler_id} value={h.handler_id}>
            {h.name}, {h.role}
          </option>
        ))}
      </select>
      <button type="submit" disabled={!handlerId || busy}>
        Sign off
      </button>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </form>
  );
}
