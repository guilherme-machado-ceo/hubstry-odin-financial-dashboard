// Camada de rede dos testes (Node). Carregada com NODE_OPTIONS=--import; o coletor não muda.
//   ODIN_REDE=gravar       consulta a fonte e guarda a resposta em ODIN_REDE_PASTA
//   ODIN_REDE=reproduzir   devolve só respostas gravadas, com o relógio da gravação
//   ODIN_REDE_FORA         trechos de URL que respondem HTTP 503, separados por vírgula; * = todas
//   ODIN_REDE_ADIANTO      segundos somados ao relógio, para simular a coleta seguinte
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import path from "node:path";

const pasta = process.env.ODIN_REDE_PASTA;
const gravar = process.env.ODIN_REDE === "gravar";
const sha256 = (b) => createHash("sha256").update(b).digest("hex");
const manifesto = gravar ? { relogio: process.env.ODIN_REDE_RELOGIO, respostas: [] } : JSON.parse(readFileSync(path.join(pasta, "manifesto.json"), "utf8"));
const agora = Date.parse(manifesto.relogio) + Number(process.env.ODIN_REDE_ADIANTO || 0) * 1000;
const fora = (process.env.ODIN_REDE_FORA || "").split(",").filter(Boolean);

const DataReal = Date;
globalThis.Date = class extends DataReal {
  constructor(...a) { if (a.length) super(...a); else super(agora); }
  static now() { return agora; }
};

// Só reduzem o tamanho: cada registro mantido fica idêntico ao original. A regra vai para o manifesto.
const json = (f) => (t) => JSON.stringify(f(JSON.parse(t)));
const RECORTES = [
  ["api.llama.fi/protocols", "categoria RWA e os quatro nomes da issue #94", json((p) => p.filter((x) => x.category === "RWA" || /^(KlimaDAO|Toucan Protocol|AtmosSoft|Moss Genomics)$/.test(x.name)))],
  ["stablecoins.llama.fi/stablecoins", "as 12 primeiras da lista", json((d) => ({ ...d, peggedAssets: d.peggedAssets.slice(0, 12) }))],
  ["news.google.com/rss", "os 4 primeiros itens", (t) => { let n = 0; return t.replace(/<item>[\s\S]*?<\/item>/g, (i) => (n++ < 4 ? i : "")); }],
  ["ourworldindata.org/grapher/consumption-co2", "cabeçalho e as cinco regiões usadas", (t) => t.split(/\r?\n/).filter((l, i) => !i || /,(BRA|CHN|IND|USA|OWID_EU27),/.test(l)).join("\n")],
];

const fetchReal = globalThis.fetch;
async function gravarResposta(url, opcoes) {
  const res = await fetchReal(url, opcoes);
  if (!res.ok) return res;
  const original = await res.text();
  const regra = RECORTES.find(([trecho]) => url.includes(trecho));
  const texto = regra ? regra[2](original) : original;
  const arquivo = `${sha256(url).slice(0, 16)}.txt`;
  writeFileSync(path.join(pasta, arquivo), texto);
  writeFileSync(path.join(pasta, `${arquivo}.json`), JSON.stringify({
    url, coletado_em: new DataReal().toISOString(), http: res.status, tipo: res.headers.get("content-type"), arquivo, sha256: sha256(texto),
    recorte: regra ? regra[1] : null, sha256_original: sha256(original),
  }));
  return new Response(texto, { status: 200, headers: { "content-type": res.headers.get("content-type") || "" } });
}

function reproduzir(url) {
  if (fora.some((t) => t === "*" || url.includes(t))) return new Response("", { status: 503 });
  const r = manifesto.respostas.find((x) => x.url === url);
  if (!r) throw new TypeError(`fetch failed: sem resposta gravada para ${url}`);
  const corpo = readFileSync(path.join(pasta, r.arquivo));
  if (sha256(corpo) !== r.sha256) throw new Error(`gravação alterada: ${r.arquivo}`);
  return new Response(corpo, { status: 200, headers: { "content-type": r.tipo || "" } });
}

globalThis.fetch = async (url, opcoes) => (gravar ? gravarResposta(String(url), opcoes) : reproduzir(String(url)));
if (!gravar) {
  const esperar = globalThis.setTimeout; // as pausas entre tentativas não precisam correr de verdade
  globalThis.setTimeout = (f, ms, ...a) => esperar(f, Math.min(ms ?? 0, 10), ...a);
}
