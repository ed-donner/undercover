import { useEffect, useState } from "react";

export async function request<T>(path: string, body?: object): Promise<T> {
  const response = await fetch(
    `/api${path}`,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : undefined,
  );
  if (!response.ok)
    throw new Error(
      `Request failed (${String(response.status)}). Please try again.`,
    );
  return response.json() as Promise<T>;
}

export function useResource<T>(path: string): {
  value: T | undefined;
  error: string;
  update: (value: T) => void;
} {
  const [result, setResult] = useState<{ path: string; value: T }>();
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      try {
        const value = await request<T>(path);
        if (active) {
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
    update: (value: T) => {
      setResult({ path, value });
    },
  };
}
