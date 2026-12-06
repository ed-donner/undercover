import { useState } from "react";
import { type Claim, type Handler, postJson, useApi } from "./api";
import { money } from "./format";

export function SignOff({
  claimId,
  payout,
  onSignedOff,
}: Readonly<{ claimId: string; payout: number; onSignedOff: () => void }>) {
  const { data: handlers } = useApi<Handler[]>("/api/handlers", null);
  const [handlerId, setHandlerId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  const signOff = () => {
    setBusy(true);
    postJson<Claim>(`/api/claims/${claimId}/sign-off`, {
      handler_id: handlerId,
    })
      .then(() => {
        setError(undefined);
        onSignedOff();
      })
      .catch((e: unknown) => {
        setError(e instanceof Error ? e.message : String(e));
      })
      .finally(() => {
        setBusy(false);
      });
  };

  return (
    <div className="sign-off">
      <label htmlFor="handler">Signing off as</label>
      <select
        id="handler"
        value={handlerId}
        onChange={(event) => {
          setHandlerId(event.target.value);
        }}
      >
        <option value="">Choose your name</option>
        {handlers
          ?.filter((handler) => handler.can_approve_over_limit)
          .map((handler) => (
            <option key={handler.handler_id} value={handler.handler_id}>
              {handler.name}
            </option>
          ))}
      </select>
      <button type="button" disabled={!handlerId || busy} onClick={signOff}>
        Sign off and pay {money(payout)}
      </button>
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
