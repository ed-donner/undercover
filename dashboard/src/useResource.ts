import { useEffect, useState } from "react";

interface Resource<T> {
  value?: T;
  error?: string;
}

export function useResource<T>(
  load: (signal: AbortSignal) => Promise<T>,
  interval?: number,
): Resource<T> {
  const [resource, setResource] = useState<Resource<T>>({});

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const read = async () => {
      try {
        const value = await load(signal);
        if (!signal.aborted) setResource({ value });
      } catch (error) {
        if (!signal.aborted) {
          const message =
            error instanceof Error ? error.message : "Request failed.";
          setResource((previous) => ({ ...previous, error: message }));
        }
      } finally {
        if (interval !== undefined && !signal.aborted) {
          timer = setTimeout(() => void read(), interval);
        }
      }
    };

    void read();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [load, interval]);

  return resource;
}
