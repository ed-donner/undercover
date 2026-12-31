export function resolveDashboardEnvironment(
  envFile: Record<string, string | undefined>,
  processEnvironment: Record<string, string | undefined>,
): {
  supabaseUrl: string;
  supabasePublishableKey: string;
};
