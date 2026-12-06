import Markdown from "react-markdown";
import { api } from "../api";
import { usePolling } from "../usePolling";

const once = () => null;

export function InstructionsPage() {
  const { data, error } = usePolling(api.instructions, once);

  if (error) {
    return <p className="message">The instructions could not be loaded.</p>;
  }
  if (!data) return <p className="message">Loading the instructions…</p>;

  return (
    <>
      <h1>The agent's instructions</h1>
      <p className="quiet">
        Read only. The UnderCover Agent fetches these at the start of every
        claim.
      </p>
      <article className="panel instructions">
        <Markdown>{data.text}</Markdown>
      </article>
    </>
  );
}
