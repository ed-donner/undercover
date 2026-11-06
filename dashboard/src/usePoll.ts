import { useEffect, useState } from "react";

/**
 * Load data now, then again every intervalMs while the component is shown.
 * With an interval of null it loads once. Call refresh to load again at once.
 */
export function usePoll<T>(
  load: () => Promise<T>,
  intervalMs: number | null,
): [T | undefined, () => void] {
  const [data, setData] = useState<T>();
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let active = true;
    const fetchNow = () => {
      load()
        .then((value) => {
          if (active) setData(value);
        })
        .catch(() => undefined);
    };
    fetchNow();
    const timer =
      intervalMs === null ? null : setInterval(fetchNow, intervalMs);
    return () => {
      active = false;
      if (timer !== null) clearInterval(timer);
    };
  }, [load, intervalMs, tick]);

  return [
    data,
    () => {
      setTick((n) => n + 1);
    },
  ];
}
