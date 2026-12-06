import { useCallback, useEffect, useState } from "react";
import { ApiError } from "./api";

export interface Loaded<T> {
  data: T | null;
  error: ApiError | Error | null;
  reload: () => void;
}

export function usePolling<T>(
  load: () => Promise<T>,
  intervalMs: number | null,
): Loaded<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => {
    setTick((n) => n + 1);
  }, []);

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
