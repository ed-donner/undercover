/** Resolve the public Supabase settings for a dashboard build. */
export function resolveDashboardEnvironment(envFile, processEnvironment) {
  return {
    supabaseUrl:
      envFile.VITE_SUPABASE_URL ?? processEnvironment.VITE_SUPABASE_URL ?? "",
    supabasePublishableKey:
      envFile.VITE_SUPABASE_PUBLISHABLE_KEY ??
      processEnvironment.VITE_SUPABASE_PUBLISHABLE_KEY ??
      "",
  };
}
