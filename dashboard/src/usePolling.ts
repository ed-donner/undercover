import { useCallback, useEffect, useState } from "react";

export const REFRESH_MS = 2000;

/** Load data now and again every REFRESH_MS, so the page follows the agent's work. */
export function usePolling<T>(load: () => Promise<T>) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<string>();

  const refresh = useCallback(() => {
    load().then(
      (value) => {
        setData(value);
        setError(undefined);
      },
      (reason: unknown) => {
        setError(reason instanceof Error ? reason.message : String(reason));
      },
    );
  }, [load]);

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, REFRESH_MS);
    return () => {
      clearInterval(timer);
    };
  }, [refresh]);

  return { data, error, refresh };
}
