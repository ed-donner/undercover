import { useCallback, useEffect, useState } from "react";

export const POLL_INTERVAL_MS = 2000;

export function usePolling<T>(load: () => Promise<T>): {
  data: T | undefined;
  refresh: () => void;
} {
  const [data, setData] = useState<T>();

  const refresh = useCallback(() => {
    void load().then(setData);
  }, [load]);

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, POLL_INTERVAL_MS);
    return () => {
      clearInterval(timer);
    };
  }, [refresh]);

  return { data, refresh };
}
