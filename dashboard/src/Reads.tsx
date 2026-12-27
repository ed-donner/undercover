import type { Read } from "./api";
import { DOCUMENTS } from "./format";

/** The sections of the wording and the manual the agent read, in order. */
export function Reads({ reads }: Readonly<{ reads: Read[] }>) {
  if (reads.length === 0) return <p className="muted">Nothing read yet.</p>;
  return (
    <ol className="reads">
      {reads.map((read) => (
        <li key={read.read_id}>
          {DOCUMENTS[read.document]}, section{" "}
          <span className="number">{read.section}</span>: {read.title}
        </li>
      ))}
    </ol>
  );
}
