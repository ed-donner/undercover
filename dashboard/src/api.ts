import { useEffect, useRef, useState } from "react";

type ResourceUpdate<T> = T | ((previous: T) => T);

export class ApiError extends Error {
  constructor(readonly status: number) {
    super(`Request failed (${String(status)}).`);
  }
}

export async function request<T>(
  path: string,
  body?: object,
  method?: "POST",
): Promise<T> {
  let options: RequestInit | undefined = method ? { method } : undefined;
  if (body) {
    options = {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    };
  }
  const response = await fetch(`/api${path}`, options);
  if (!response.ok) throw new ApiError(response.status);
  return response.json() as Promise<T>;
}

export function useResource<T>(path: string): {
  value: T | undefined;
  error: string;
  update: (value: ResourceUpdate<T>) => void;
} {
  const [result, setResult] = useState<{ path: string; value: T }>();
  const [error, setError] = useState("");
  const revision = useRef(0);
  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      const startedAtRevision = revision.current;
      try {
        const value = await request<T>(path);
        if (active && revision.current === startedAtRevision) {
          setResult({ path, value });
          setError("");
        }
      } catch {
        if (active)
          setError("Could not load the latest data. Retrying automatically.");
      } finally {
        if (active)
          timer = setTimeout(() => {
            void refresh();
          }, 1500);
      }
    }
    void refresh();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [path]);
  return {
    value: result?.path === path ? result.value : undefined,
    error,
    update: (value: ResourceUpdate<T>) => {
      revision.current += 1;
      setResult((previous) => {
        if (typeof value !== "function") return { path, value };
        if (previous?.path !== path) return previous;
        return { path, value: (value as (previous: T) => T)(previous.value) };
      });
    },
  };
}
