import { useCallback, useEffect, useState } from "react";

export interface Loaded<T> {
  data: T | null;
  error: Error | null;
  reload: () => void;
}

/** Load data, then again every `every(data)` milliseconds, until that is null or loading fails. */
export function usePolling<T>(
  load: () => Promise<T>,
  every: (data: T | null) => number | null,
): Loaded<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => {
    setTick((n) => n + 1);
  }, []);
  const intervalMs = error ? null : every(data);

  useEffect(() => {
    let active = true;
    load()
      .then((value) => {
        if (active) {
          setData(value);
          setError(null);
        }
      })
      .catch((reason: unknown) => {
        if (active) setError(reason as Error);
      });
    return () => {
      active = false;
    };
  }, [load, tick]);

  useEffect(() => {
    if (intervalMs === null) return;
    const timer = setInterval(reload, intervalMs);
    return () => {
      clearInterval(timer);
    };
  }, [intervalMs, reload]);

  return { data, error, reload };
}
