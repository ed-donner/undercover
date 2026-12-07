import { fetchInstructions } from "./api";
import { useApi } from "./useApi";

export function InstructionsPage() {
  const { data, error } = useApi(fetchInstructions, null);

  return (
    <>
      <h1>The agent's instructions</h1>
      <p className="muted">
        The UnderCover Agent follows these instructions on every claim. They are
        read only.
      </p>
      {error && (
        <p className="alert" role="alert">
          The instructions can't be loaded: {error}
        </p>
      )}
      {data && (
        <div className="panel">
          <pre className="instructions">{data.instructions}</pre>
        </div>
      )}
    </>
  );
}
