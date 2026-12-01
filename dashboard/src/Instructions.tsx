import { api } from "./api";
import { usePoll } from "./usePoll";

export function Instructions() {
  const [instructions] = usePoll(api.getInstructions, null);

  return (
    <>
      <h1>Agent instructions</h1>
      <p className="muted">
        What the UnderCover Agent is told before it runs the queue, before it
        chooses the sections each claim needs, and before it works each claim.
        Read only.
      </p>
      {instructions ? (
        <>
          <section className="panel" aria-label="Running the queue">
            <h2>Running the queue</h2>
            <pre className="instructions">{instructions.queue}</pre>
          </section>
          <section className="panel" aria-label="Choosing the sections">
            <h2>Choosing the sections</h2>
            <pre className="instructions">{instructions.detective}</pre>
          </section>
          <section className="panel" aria-label="Working a claim">
            <h2>Working a claim</h2>
            <pre className="instructions">{instructions.claim}</pre>
          </section>
        </>
      ) : (
        <section className="panel">
          <p className="muted">Loading the instructions</p>
        </section>
      )}
    </>
  );
}
