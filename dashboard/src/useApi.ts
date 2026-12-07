import { useCallback, useEffect, useState } from "react";

export const POLL_MS = 2000;

export function errorMessage(failure: unknown): string {
  return failure instanceof Error ? failure.message : String(failure);
}

interface Loaded<T> {
  data: T | undefined;
  error: string | undefined;
  reload: () => void;
}

/** Load data from the API, and load it again every pollMs if that's given. */
export function useApi<T>(
  load: () => Promise<T>,
  pollMs: number | null,
): Loaded<T> {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<string>();
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let active = true;
    const fetchNow = () => {
      load().then(
        (loaded) => {
          if (active) {
            setData(loaded);
            setError(undefined);
          }
        },
        (failure: unknown) => {
          if (active) setError(errorMessage(failure));
        },
      );
    };
    fetchNow();
    const timer = pollMs === null ? undefined : setInterval(fetchNow, pollMs);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [load, pollMs, version]);

  const reload = useCallback(() => {
    setVersion((v) => v + 1);
  }, []);

  return { data, error, reload };
}
