// ============================================================
// ODIN — monitoramento de erros com Sentry (sem IA no conteúdo)
// Capta erros de JavaScript dos visitantes, desempenho por amostragem e
// replay apenas das sessões com erro (textos e entradas mascarados).
// Não envia dados pessoais (dataCollection restrito) e o projeto descarta o IP.
// O DSN é público por desenho (vai no bundle do navegador); pode ser
// trocado pela variável VITE_SENTRY_DSN no build.
// ============================================================
import * as Sentry from "@sentry/react";

const DEFAULT_DSN =
  "https://10271c6df3e8a17bd042f3424c9d981d@o4512527076425728.ingest.us.sentry.io/4512527407906816";

/** Identifica a cópia do dashboard pelo host, para separar no painel do Sentry. */
function environmentFromHost(host: string): string | null {
  if (host === "localhost" || host === "127.0.0.1") return null; // dev local: desligado
  if (host === "odin-data.hubstry.dev" || host.endsWith(".run.app")) return "gcp-cloud-run";
  if (host.endsWith(".github.io")) return "github-pages";
  if (host.endsWith(".vercel.app")) {
    return host === "hubstry-odin-financial-dashboard.vercel.app" ? "vercel" : "vercel-preview";
  }
  return "other";
}

export function initSentry(): void {
  const environment = environmentFromHost(window.location.hostname);
  if (!environment) return;

  Sentry.init({
    dsn: import.meta.env.VITE_SENTRY_DSN || DEFAULT_DSN,
    environment,
    release: __ODIN_RELEASE__,
    // Sem dados pessoais: nada de usuário, cookies, cabeçalhos, corpos ou query string.
    // O IP é descartado também nas configurações do projeto no Sentry.
    dataCollection: { userInfo: false, cookies: false, httpHeaders: false, httpBodies: [], urlQueryParams: false },
    integrations: [
      Sentry.browserTracingIntegration(),
      Sentry.replayIntegration({ maskAllText: true, maskAllInputs: true, blockAllMedia: true }),
    ],
    tracesSampleRate: 0.1,
    replaysSessionSampleRate: 0,
    replaysOnErrorSampleRate: 1.0,
  });
}
