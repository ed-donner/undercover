import { loadInstructions } from "../api";
import { usePolling } from "../usePolling";

function InstructionsPanel({
  title,
  text,
}: Readonly<{ title: string; text: string | undefined }>) {
  return (
    <section className="panel">
      <h2>{title}</h2>
      <pre className="instructions">{text ?? "Loading"}</pre>
    </section>
  );
}

export function InstructionsPage() {
  const { data } = usePolling(loadInstructions);
  return (
    <>
      <h1>Agent instructions</h1>
      <p className="note">
        Read only. These are the instructions the agent works from.
      </p>
      <InstructionsPanel title="Running the queue" text={data?.queue} />
      <InstructionsPanel title="Working a claim" text={data?.claim} />
    </>
  );
}
