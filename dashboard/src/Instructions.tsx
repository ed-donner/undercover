import { useEffect, useState } from "react";
import { type AgentInstructions, getInstructions } from "./api";

export function Instructions() {
  const [instructions, setInstructions] = useState<AgentInstructions | null>(
    null,
  );

  useEffect(() => {
    void getInstructions().then(setInstructions);
  }, []);

  return (
    <>
      <section className="panel">
        <h1>Agent instructions</h1>
        <p className="muted">What the UnderCover Agent is told. Read only.</p>
        <h2>Running the queue</h2>
        <pre className="text">{instructions?.queue ?? "Loading"}</pre>
      </section>
      <section className="panel">
        <h2>Working a claim</h2>
        <pre className="text">{instructions?.claim ?? "Loading"}</pre>
      </section>
    </>
  );
}
