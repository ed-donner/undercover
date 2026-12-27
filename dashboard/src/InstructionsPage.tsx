import { getInstructions } from "./api";
import { Loaded } from "./Loaded";
import { Panel } from "./Panel";
import { usePolling } from "./usePolling";

export function InstructionsPage() {
  const instructions = usePolling(getInstructions, null);
  return (
    <>
      <h1>The agent's instructions</h1>
      <p className="muted">
        The UnderCover Agent runs the queue and works each claim from these
        instructions. They can be read here but not changed.
      </p>
      <Loaded state={instructions} what="the instructions">
        {({ queue, claim }) => (
          <div className="column">
            <Panel title="Running the queue">
              <div className="instructions">{queue}</div>
            </Panel>
            <Panel title="Working a claim">
              <div className="instructions">{claim}</div>
            </Panel>
          </div>
        )}
      </Loaded>
    </>
  );
}
