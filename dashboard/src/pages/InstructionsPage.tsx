import { loadInstructions } from "../api";
import { usePolling } from "../usePolling";

export function InstructionsPage() {
  const { data } = usePolling(loadInstructions);
  return (
    <>
      <h1>Agent instructions</h1>
      <p className="note">
        Read only. These are the instructions the agent works from.
      </p>
      <section className="panel">
        <pre className="instructions">{data?.text ?? "Loading"}</pre>
      </section>
    </>
  );
}
