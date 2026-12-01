import { useState } from "react";
import { api } from "./api";
import { errorMessage } from "./format";

export function ResetData({ onReset }: Readonly<{ onReset: () => void }>) {
  const [confirming, setConfirming] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [error, setError] = useState<string>();

  const reset = () => {
    setResetting(true);
    setError(undefined);
    api
      .resetData()
      .then(() => {
        setConfirming(false);
        onReset();
      })
      .catch((reason: unknown) => {
        setError(errorMessage(reason));
      })
      .finally(() => {
        setResetting(false);
      });
  };

  return (
    <div className="reset" role="group" aria-label="Reset the data">
      {confirming ? (
        <>
          <span>
            Clear every decision, payment, run and step, and put every claim
            back in the queue?
          </span>
          <button
            type="button"
            className="danger"
            onClick={reset}
            disabled={resetting}
          >
            {resetting ? "Resetting" : "Yes, reset"}
          </button>
          <button
            type="button"
            className="secondary"
            onClick={() => {
              setConfirming(false);
              setError(undefined);
            }}
            disabled={resetting}
          >
            Cancel
          </button>
        </>
      ) : (
        <button
          type="button"
          className="secondary"
          onClick={() => {
            setConfirming(true);
          }}
        >
          Reset the data
        </button>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
