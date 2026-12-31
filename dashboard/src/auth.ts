import { createClient, type Session } from "@supabase/supabase-js";

export interface Handler {
  handler_id: string;
  name: string;
  email: string;
  can_approve_over_limit: boolean;
}

export const supabase = createClient(
  import.meta.env.VITE_SUPABASE_URL ?? window.location.origin,
  import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY ?? "test-publishable-key",
);

export async function currentSession(): Promise<Session | null> {
  const { data } = await supabase.auth.getSession();
  return data.session;
}

export async function apiRequest<T>(
  path: string,
  init?: { method?: "POST" | "PUT"; body?: string },
): Promise<T> {
  const session = await currentSession();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (session?.access_token) {
    headers.Authorization = `Bearer ${session.access_token}`;
  }
  const response = await fetch(path, { ...init, headers });
  if (!response.ok) {
    const body = (await response.json()) as { detail?: string };
    throw new Error(body.detail ?? "Request failed");
  }
  return (await response.json()) as T;
}
