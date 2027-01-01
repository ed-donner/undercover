import { useApi } from "./useApi";

export function InstructionsPage() {
  const { data } = useApi<{ text: string }>("/api/instructions", false);
  return (
    <>
      <h1>The agent&apos;s instructions</h1>
      <p className="muted">
        What the UnderCover Agent is told before it works each claim. Read only.
      </p>
      <section className="panel">
        {data ? (
          <pre className="instructions">{data.text}</pre>
        ) : (
          <p className="muted">Loading the instructions</p>
        )}
      </section>
    </>
  );
}
