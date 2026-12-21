import { type ReactNode, useId } from "react";

/** A rounded panel, named by its heading. */
export function Panel({
  title,
  children,
}: Readonly<{ title: string; children: ReactNode }>) {
  const id = useId();
  return (
    <section className="panel" aria-labelledby={id}>
      <h2 id={id}>{title}</h2>
      {children}
    </section>
  );
}
