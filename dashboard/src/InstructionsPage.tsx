import { getInstructions } from "./api";
import { Loaded } from "./Loaded";
import { usePolling } from "./usePolling";

export function InstructionsPage() {
  const instructions = usePolling(getInstructions, null);
  return (
    <>
      <h1>The agent's instructions</h1>
      <p className="muted">
        The UnderCover Agent works every claim from these instructions. They can
        be read here but not changed.
      </p>
      <section className="panel">
        <Loaded state={instructions} what="the instructions">
          {({ text }) => <div className="instructions">{text}</div>}
        </Loaded>
      </section>
    </>
  );
}
