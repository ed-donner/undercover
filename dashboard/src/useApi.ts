import { useCallback, useEffect, useState } from "react";
import { ApiError, getJson } from "./api";

export const POLL_MS = 2000;

export interface Loaded<T> {
  data: T | undefined;
  status: number | undefined;
  reload: () => void;
}

/** Fetch a URL, and fetch it again every two seconds when poll is set. */
export function useApi<T>(url: string, poll: boolean): Loaded<T> {
  const [data, setData] = useState<T>();
  const [status, setStatus] = useState<number>();
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let active = true;
    const load = () => {
      getJson<T>(url).then(
        (loaded) => {
          if (!active) return;
          setData(loaded);
          setStatus(undefined);
        },
        (error: unknown) => {
          if (active) setStatus(error instanceof ApiError ? error.status : 0);
        },
      );
    };
    load();
    const timer = poll ? setInterval(load, POLL_MS) : undefined;
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [url, poll, tick]);

  const reload = useCallback(() => {
    setTick((t) => t + 1);
  }, []);
  return { data, status, reload };
}
