import { getInstructions } from "./api";
import { usePolling } from "./usePolling";

export function InstructionsPage() {
  const { data, error } = usePolling(getInstructions, null);

  return (
    <>
      <div className="page-title">
        <h1>Agent instructions</h1>
      </div>
      <p className="notice">
        Read only. The UnderCover Agent reads these instructions at the start of
        every claim.
      </p>
      {error && <p className="error">The backend isn't responding: {error}</p>}
      {data && (
        <section className="panel">
          <pre className="instructions">{data.content}</pre>
        </section>
      )}
    </>
  );
}
