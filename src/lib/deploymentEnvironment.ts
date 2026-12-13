/** Identifica a cópia do dashboard pelo host, para separar no painel do Sentry. */
export function environmentFromHost(host: string): string | null {
  if (host === "localhost" || host === "127.0.0.1") return null; // dev local: desligado
  if (host === "odin-data.hubstry.dev" || host.endsWith(".run.app")) return "gcp-cloud-run";
  if (host.endsWith(".github.io")) return "github-pages";
  if (host.endsWith(".vercel.app")) {
    return host === "hubstry-odin-financial-dashboard.vercel.app" ? "vercel" : "vercel-preview";
  }
  return "other";
}

export function shouldLoadVercelAnalytics(env: string | null): boolean {
  return env === "vercel" || env === "vercel-preview";
}
