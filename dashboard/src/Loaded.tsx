import type { ReactNode } from "react";
import { label } from "./format";
import type { Loading } from "./usePolling";

/** Show what was loaded, or say that it is loading or could not be loaded. */
export function Loaded<T>({
  state,
  what,
  children,
}: Readonly<{
  state: Loading<T>;
  what: string;
  children: (data: T) => ReactNode;
}>) {
  if (state.error) {
    return (
      <p role="alert" className="alert">
        {label(what)} could not be loaded. {state.error}
      </p>
    );
  }
  if (state.data === undefined) return <p className="muted">Loading {what}…</p>;
  return <>{children(state.data)}</>;
}
