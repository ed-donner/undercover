import type { Claim } from "./api";

export function SectionsRead({ claim }: Readonly<{ claim: Claim }>) {
  const latestThread = claim.sections_read.at(-1)?.thread_id;
  const latest = claim.sections_read.filter(
    (read) => read.thread_id === latestThread,
  );
  const sections = [
    ...new Map(latest.map((read) => [read.section_id, read])).values(),
  ];

  return (
    <section className="panel" aria-label="What the agent read">
      <h2>What the agent read</h2>
      {sections.length === 0 ? (
        <p className="muted">
          The agent has not read the wording or the manual for this claim yet.
        </p>
      ) : (
        <ul className="reads">
          {sections.map((read) => (
            <li key={read.section_id}>
              <span className="mono">{read.section_id}</span>
              <span>{read.title}</span>
              <span className="muted">{read.document}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
