import { useCallback, useEffect, useState } from "react";

export function usePolling<T>(
  load: () => Promise<T>,
  every: number | ((data: T | undefined) => number),
) {
  const [data, setData] = useState<T>();
  const [failed, setFailed] = useState(false);
  const [version, setVersion] = useState(0);
  const intervalMs = typeof every === "number" ? every : every(data);

  useEffect(() => {
    let active = true;
    const tick = () => {
      load().then(
        (value) => {
          if (!active) return;
          setData(value);
          setFailed(false);
        },
        () => {
          if (active) setFailed(true);
        },
      );
    };
    tick();
    const timer = setInterval(tick, intervalMs);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [load, intervalMs, version]);

  const reload = useCallback(() => {
    setVersion((current) => current + 1);
  }, []);

  return { data, failed, reload };
}
