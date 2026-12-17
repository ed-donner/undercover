import { useCallback, useEffect, useState } from "react";

export interface Polled<T> {
  data: T | undefined;
  error: string | undefined;
  refresh: () => void;
}

/** Load data now and again every intervalMs, or once when intervalMs is null. */
export function usePolling<T>(
  load: () => Promise<T>,
  intervalMs: number | null,
): Polled<T> {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<string>();
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let active = true;
    const tick = () => {
      load().then(
        (value) => {
          if (active) {
            setData(value);
            setError(undefined);
          }
        },
        (reason: unknown) => {
          if (active) setError(String(reason));
        },
      );
    };
    tick();
    const timer =
      intervalMs === null ? undefined : setInterval(tick, intervalMs);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [load, intervalMs, version]);

  const refresh = useCallback(() => {
    setVersion((v) => v + 1);
  }, []);
  return { data, error, refresh };
}
