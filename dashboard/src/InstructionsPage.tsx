import { useEffect, useState } from "react";
import { getInstructions } from "./api";

export function InstructionsPage() {
  const [text, setText] = useState<string>();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    getInstructions().then(
      (instructions) => {
        setText(instructions.text);
      },
      () => {
        setFailed(true);
      },
    );
  }, []);

  return (
    <>
      <header className="page-header">
        <h1>Agent instructions</h1>
        <p className="muted">
          What the UnderCover Agent follows on every claim. Read only.
        </p>
      </header>
      {text === undefined ? (
        <p className="muted">
          {failed ? "Could not load the instructions." : "Loading"}
        </p>
      ) : (
        <pre className="panel instructions">{text}</pre>
      )}
    </>
  );
}
