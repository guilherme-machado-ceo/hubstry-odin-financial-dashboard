/** Versão do build (package.json + commit), injetada pelo vite.config.ts para o Sentry. */
declare const __ODIN_RELEASE__: string;

interface ImportMetaEnv {
  readonly VITE_SENTRY_DSN?: string;
}
