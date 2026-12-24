import { useState } from "react";
import { request, useResource } from "./api";
import type { Claim, Handler } from "./types";
import { money } from "./types";

export function PaymentControls({
  claim,
  onUpdate,
}: Readonly<{
  claim: Claim;
  onUpdate: (claim: Claim) => void;
}>) {
  const { value: handlers, error: handlerError } =
    useResource<Handler[]>("/handlers");
  const [handler, setHandler] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const needsSignOff = claim.state === "waiting_for_sign_off";
  async function submit() {
    setPending(true);
    setError("");
    try {
      if (needsSignOff) {
        const signed = await request<Claim>(
          `/claims/${claim.claim_id}/sign-off`,
          { handler_id: handler },
        );
        onUpdate(signed);
      }
      const paid = await request<Claim>(`/claims/${claim.claim_id}/payment`, {
        amount: claim.decision?.payout,
        decision_thread_id: claim.decision?.thread_id,
      });
      onUpdate(paid);
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : "Unable to complete payment.",
      );
    } finally {
      setPending(false);
    }
  }
  const actionLabel = needsSignOff ? "Sign off and pay" : "Retry payment";
  return (
    <section className="panel payment-controls" aria-label="Payment controls">
      <h3>
        {needsSignOff
          ? "Handler sign-off required"
          : "Approved payment pending"}
      </h3>
      <p>
        {needsSignOff
          ? `A handler must sign off this ${money(claim.decision?.payout ?? "0")} approval before payment.`
          : "The approval is recorded. You can retry the separate simulated payment."}
      </p>
      {needsSignOff && (
        <>
          {handlerError && <p role="alert">{handlerError}</p>}
          <label htmlFor="handler">Eligible handler</label>
          <select
            id="handler"
            value={handler}
            disabled={pending}
            onChange={(event) => {
              setHandler(event.target.value);
            }}
          >
            <option value="">Select a handler</option>
            {handlers
              ?.filter((item) => item.can_approve_over_limit)
              .map((item) => (
                <option key={item.handler_id} value={item.handler_id}>
                  {item.name}
                </option>
              ))}
          </select>
        </>
      )}
      {error && (
        <p role="alert">
          {error} Any recorded sign-off is retained. Check the latest payment
          status before retrying.
        </p>
      )}
      <button
        className="primary"
        disabled={pending || (needsSignOff && !handler)}
        onClick={() => {
          void submit();
        }}
      >
        {pending ? "Processing…" : actionLabel}
      </button>
      <p className="muted">Simulated payment · No funds are transferred.</p>
    </section>
  );
}
