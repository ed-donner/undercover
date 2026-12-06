import { useApi } from "./api";

export function Instructions() {
  const { data, error } = useApi<{ text: string }>("/api/instructions", null);

  return (
    <>
      <h1>Agent instructions</h1>
      <p className="muted">
        What the UnderCover Agent is told to do. Read only.
      </p>
      {error && <p role="alert">Couldn't load the instructions: {error}</p>}
      <section className="panel">
        <pre className="instructions">{data?.text ?? "Loading"}</pre>
      </section>
    </>
  );
}
