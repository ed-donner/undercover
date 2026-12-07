import { useEffect, useState } from "react";
import { getInstructions } from "./api";

export function Instructions() {
  const [text, setText] = useState<string | null>(null);

  useEffect(() => {
    void getInstructions().then((result) => {
      setText(result.text);
    });
  }, []);

  return (
    <section className="panel">
      <h1>Agent instructions</h1>
      <p className="muted">What the UnderCover Agent is told. Read only.</p>
      <pre className="text">{text ?? "Loading"}</pre>
    </section>
  );
}
