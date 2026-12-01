import path from "path"
import { readFileSync } from "fs"
import react from "@vitejs/plugin-react"
import { defineConfig, type PluginOption } from "vite"
import { inspectAttr } from 'kimi-plugin-inspect-react'
import { sentryVitePlugin } from "@sentry/vite-plugin"

// Dynamic base: GitHub Pages needs /hubstry-odin-financial-dashboard/, others use /
const base = process.env.VITE_BASE_PATH || '/';

// Versão para o Sentry: package.json + commit (Vercel, GitHub Actions ou Cloud Build).
const pkg = JSON.parse(readFileSync(path.resolve(__dirname, "package.json"), "utf8")) as { version: string };
const sha = (process.env.VERCEL_GIT_COMMIT_SHA || process.env.GITHUB_SHA || process.env.COMMIT_SHA || "").slice(0, 7);
const release = `odin-dashboard@${pkg.version}${sha ? `+${sha}` : ""}`;

// Source maps só vão ao Sentry quando houver token no build; depois são apagados do dist.
const sentryToken = process.env.SENTRY_AUTH_TOKEN;
const plugins: PluginOption[] = [inspectAttr(), react()];
if (sentryToken) {
  plugins.push(sentryVitePlugin({
    org: "guilherme-machado-estudos",
    project: "odin-dashboard",
    authToken: sentryToken,
    release: { name: release },
    sourcemaps: { filesToDeleteAfterUpload: ["./dist/**/*.map"] },
    telemetry: false,
  }));
}

export default defineConfig({
  base,
  plugins,
  define: { __ODIN_RELEASE__: JSON.stringify(release) },
  server: { port: 3000 },
  resolve: { alias: { "@": path.resolve(__dirname, "./src") } },
  build: {
    sourcemap: sentryToken ? "hidden" : false,
    cssMinify: true,
    minify: 'esbuild',
  },
});
