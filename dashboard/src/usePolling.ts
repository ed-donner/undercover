import { useCallback, useEffect, useState } from "react";
import { errorMessage } from "./format";

export const REFRESH_MS = 2000;

export interface Loading<T> {
  data?: T;
  error?: string;
  refresh: () => void;
}

/**
 * Load data now and again every refreshMs, so the page follows the agent's work.
 * With refreshMs null it loads once.
 */
export function usePolling<T>(
  load: () => Promise<T>,
  refreshMs: number | null = REFRESH_MS,
): Loading<T> {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<string>();

  const refresh = useCallback(() => {
    load().then(
      (value) => {
        setData(value);
        setError(undefined);
      },
      (reason: unknown) => {
        setError(errorMessage(reason));
      },
    );
  }, [load]);

  useEffect(() => {
    refresh();
    if (refreshMs === null) return;
    const timer = setInterval(refresh, refreshMs);
    return () => {
      clearInterval(timer);
    };
  }, [refresh, refreshMs]);

  return { data, error, refresh };
}
