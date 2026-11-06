import { api } from "./api";
import { usePoll } from "./usePoll";

export function Instructions() {
  const [instructions] = usePoll(api.getInstructions, null);

  return (
    <>
      <h1>Agent instructions</h1>
      <p className="muted">
        What the UnderCover Agent is told before it works a claim. Read only.
      </p>
      <section className="panel">
        {instructions ? (
          <pre className="instructions">{instructions.text}</pre>
        ) : (
          <p className="muted">Loading the instructions</p>
        )}
      </section>
    </>
  );
}
