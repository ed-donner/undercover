import { type SubmitEvent, useState } from "react";
import { postJson } from "./api";
import type { Claim, Handler } from "./types";
import { useApi } from "./useApi";

export function SignOffForm({
  claimId,
  onSignedOff,
}: Readonly<{ claimId: string; onSignedOff: () => void }>) {
  const { data: handlers } = useApi<Handler[]>("/api/handlers", false);
  const [handlerId, setHandlerId] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  const submit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    setBusy(true);
    setFailed(false);
    postJson<Claim>(`/api/claims/${claimId}/sign-off`, {
      handler_id: handlerId,
    }).then(onSignedOff, () => {
      setFailed(true);
      setBusy(false);
    });
  };

  return (
    <form className="sign-off" onSubmit={submit}>
      <label htmlFor="handler">Signed off by</label>
      <select
        id="handler"
        value={handlerId}
        onChange={(event) => {
          setHandlerId(event.target.value);
        }}
      >
        <option value="">Choose a handler</option>
        {handlers
          ?.filter((h) => h.can_approve_over_limit)
          .map((h) => (
            <option key={h.handler_id} value={h.handler_id}>
              {h.name}
            </option>
          ))}
      </select>
      <button type="submit" disabled={!handlerId || busy}>
        Sign off and pay
      </button>
      {failed && (
        <p role="alert" className="alert">
          The sign-off did not go through. Reload the claim and try again.
        </p>
      )}
    </form>
  );
}
