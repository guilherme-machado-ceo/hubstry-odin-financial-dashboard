import { test } from "node:test";
import assert from "node:assert/strict";
import { classifySnapshot, fetchSnapshot, CLOCK_SKEW_MS } from "../src/lib/api.ts";
import { climateIntegrity } from "../src/lib/climateProvenance.ts";
const now = Date.parse("2026-12-13T12:00:00Z");
const fallback = { price: 1 };
const valid = d => typeof d?.price === "number";
const envelope = offset => ({ data: { price: 2 }, updatedAt: new Date(now + offset).toISOString() });
const classify = value => classifySnapshot(value, fallback, valid, 3600000, now);
test("missing data uses fallback", () => assert.equal(classify({updatedAt: envelope(0).updatedAt}).origin, "fallback"));
test("invalid structure uses fallback", () => assert.equal(classify({...envelope(0), data: {price:"2"}}).origin, "fallback"));
test("valid snapshot", () => assert.equal(classify(envelope(0)).freshness, "fresh"));
test("stale snapshot retains provenance", () => {const r=classify(envelope(-3600001)); assert.equal(r.origin,"snapshot"); assert.equal(r.freshness,"stale");});
test("future within tolerance is accepted with unknown freshness", () => {const r=classify(envelope(CLOCK_SKEW_MS)); assert.equal(r.origin,"snapshot"); assert.equal(r.freshness,"unknown");});
test("future outside tolerance uses fallback", () => assert.equal(classify(envelope(CLOCK_SKEW_MS+1)).origin,"fallback"));
test("HTML 200 uses fallback without parsing", async t => {t.mock.method(globalThis,"fetch",async()=>new Response("<html></html>",{headers:{"content-type":"text/html"}})); assert.equal((await fetchSnapshot("test.json",fallback,valid)).origin,"fallback");});
test("timeout uses fallback", async t => {t.mock.method(globalThis,"fetch",async()=>{throw new DOMException("timeout","TimeoutError")}); assert.equal((await fetchSnapshot("test.json",fallback,valid)).origin,"fallback");});
for (const [count,expected] of [[8,"complete"],[3,"partial"],[0,"fallback"]]) test("climate "+count+"/8",()=>assert.equal(climateIntegrity(Array.from({length:count},(_,i)=>String(i)),8),expected));

import { validCrypto, validStables, validRwa, validOwid, validArchiveSeries } from "../src/lib/snapshotValidators.ts";
test("crypto validator accepts valid rows and rejects invalid prices", () => {
  const row = {id:"btc",name:"Bitcoin",symbol:"BTC",priceUsd:10};
  assert.equal(validCrypto({assets:[row]}),true);
  assert.equal(validCrypto({assets:[{...row,priceUsd:"10"}]}),false);
});
test("stablecoin validator rejects missing total", () => {
  const assets = [{name:"Tether",symbol:"USDT",mcapUsd:10}];
  assert.equal(validStables({assets,totalMcapUsd:10}),true);
  assert.equal(validStables({assets}),false);
});
test("RWA validator preserves nullable carbon fields", () => {
  const row = {name:"RWA",tvlUsd:10,chains:["Ethereum"],category:"credit"};
  const tokenizedCarbon = [{name:"Carbon",tvlUsd:null,category:null}];
  assert.equal(validRwa({rwa:[row],tokenizedCarbon}),true);
  assert.equal(validRwa({rwa:[{...row,category:null}],tokenizedCarbon}),false);
});
test("OWID validator rejects malformed points", () => {
  const row = {code:"BRA",country:"Brazil",points:[[2020,2]]};
  assert.equal(validOwid({series:[row]}),true);
  assert.equal(validOwid({series:[{...row,points:[[2020,null]]}]}),false);
});
test("archive validator rejects empty, mismatched and nonfinite series", () => {
  assert.equal(validArchiveSeries([1,2],[3,4]),true);
  for (const [a,b] of [[[],[]],[[1],[2,3]],[[NaN],[1]],[[1],[null]]]) assert.equal(validArchiveSeries(a,b),false);
});

import { loadClimate, FALLBACK_CLIMATE } from "../src/lib/loadClimate.ts";
test("climate loader distinguishes full archive success and full fallback", async () => {
  const now = new Date("2026-12-13T12:00:00Z");
  let calls = 0;
  const full = await loadClimate("en", async () => {
    calls++;
    return new Response(JSON.stringify({daily:{temperature_2m_mean:[20],precipitation_sum:[100]}}), {headers:{"content-type":"application/json"}});
  }, now);
  assert.equal(calls, 8);
  assert.equal(full.results.length, 8);
  assert.equal(full.successful.length, 8);
  calls = 0;
  const failed = await loadClimate("en", async () => {
    calls++;
    throw new Error("offline");
  }, now);
  assert.equal(calls, 8);
  assert.equal(failed.successful.length, 0);
  assert.deepEqual(failed.results, FALLBACK_CLIMATE);
});

import { environmentFromHost, shouldLoadVercelAnalytics } from "../src/lib/deploymentEnvironment.ts";
for (const [host, env, enabled] of [
  ["hubstry-odin-financial-dashboard.vercel.app", "vercel", true],
  ["odin-preview.vercel.app", "vercel-preview", true],
  ["odin-data.hubstry.dev", "gcp-cloud-run", false],
  ["xyz.run.app", "gcp-cloud-run", false],
  ["hubstry.github.io", "github-pages", false],
  ["localhost", null, false],
  ["127.0.0.1", null, false],
  ["example.org", "other", false],
]) test("analytics policy: " + host, () => {
  assert.equal(environmentFromHost(host), env);
  assert.equal(shouldLoadVercelAnalytics(env), enabled);
});

import { startPolling } from "../src/lib/browserPolling.ts";
test("climate partial success preserves order and caps concurrency at three", async () => {
  let active = 0, peak = 0, calls = 0;
  const result = await loadClimate("en", async () => {
    const index = calls++;
    peak = Math.max(peak, ++active);
    await Promise.resolve();
    active--;
    if (index % 2) throw new Error("offline");
    return new Response(JSON.stringify({daily:{temperature_2m_mean:[20],precipitation_sum:[100]}}), {headers:{"content-type":"application/json"}});
  });
  assert.equal(peak, 3);
  assert.equal(calls, 8);
  assert.equal(result.successful.length, 4);
  assert.deepEqual(result.results.map(row => row.city), FALLBACK_CLIMATE.map(row => row.city));
  assert.deepEqual(result.results[1], FALLBACK_CLIMATE[1]);
});

test("polling pauses hidden and stops after two consecutive failures", async t => {
  t.mock.timers.enable({apis:["setInterval"]});
  const visibility = new EventTarget();
  visibility.visibilityState = "hidden";
  let calls = 0;
  const flush = async () => { for (let i=0;i<10;i++) await Promise.resolve(); };
  const stop = startPolling(async () => { calls++; return false; }, 100, visibility);
  try {
    t.mock.timers.tick(500);
    await flush();
    assert.equal(calls, 0);
    visibility.visibilityState = "visible";
    visibility.dispatchEvent(new Event("visibilitychange"));
    await flush();
    assert.equal(calls, 1);
    visibility.visibilityState = "hidden";
    visibility.dispatchEvent(new Event("visibilitychange"));
    t.mock.timers.tick(500);
    await flush();
    assert.equal(calls, 1);
    visibility.visibilityState = "visible";
    visibility.dispatchEvent(new Event("visibilitychange"));
    await flush();
    assert.equal(calls, 2);
    t.mock.timers.tick(1000);
    visibility.dispatchEvent(new Event("visibilitychange"));
    await flush();
    assert.equal(calls, 2);
  } finally { stop(); }
});

import { validQuotes, publishableQuotes, quoteStatus } from "../src/lib/quotes.ts";
import { fetchQuotes, parsePtax, collectPtax } from "../scripts/fetch-quotes.mjs";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

const quoteNow = Date.parse("2026-12-13T12:00:00Z");
const quoteFixture = { brent: {date:"2026-12-11",value:70}, wti:{date:"2026-12-10",value:65}, ptax:{date:"2026-12-11",value:5.2} };
test("quotes validate present positive finite observations and real dates", () => {
  assert.equal(validQuotes(quoteFixture, quoteNow), true);
  for (const value of [0, -1, Infinity, NaN, "70"]) {
    assert.equal(validQuotes({...quoteFixture, brent:{date:"2026-12-11",value}}, quoteNow), false);
  }
  assert.equal(validQuotes({...quoteFixture, wti:[]}, quoteNow), false);
  assert.equal(validQuotes({brent:quoteFixture.brent}, quoteNow), true);
  assert.equal(validQuotes({}, quoteNow), false);
  assert.equal(validQuotes({...quoteFixture, ptax:{date:"2026-02-30",value:5}}, quoteNow), false);
});
test("quote publication age and display freshness use observation dates", () => {
  const old = {...quoteFixture, brent:{date:"2026-11-28",value:70}};
  assert.equal(publishableQuotes(quoteFixture, quoteNow), true);
  assert.equal(publishableQuotes(old, quoteNow), false);
  assert.equal(validQuotes(old, quoteNow), true);
  assert.equal(quoteStatus("brent",old.brent,"snapshot","fresh",quoteNow),"stale");
  assert.equal(quoteStatus("brent",quoteFixture.brent,"snapshot","fresh",quoteNow),"fresh");
  assert.equal(quoteStatus("brent",quoteFixture.brent,"snapshot","stale",quoteNow),"stale");
  assert.equal(quoteStatus("brent",quoteFixture.brent,"fallback","unknown",quoteNow),"fallback");
});
test("PTAX parser selects latest valid observation", () => {
  assert.deepEqual(parsePtax([{data:"11/12/2026",valor:"5.2"},{data:"10/12/2026",valor:"5.1"}]), quoteFixture.ptax);
  assert.throws(() => parsePtax([]));
});
test("failed quote collection preserves previous published bytes", async () => {
  const dir = await mkdtemp(join(tmpdir(),"odin-quotes-"));
  const csv = async url => {
    const id = new URL(url).searchParams.get("id");
    return "observation_date," + id + "\\n2026-12-11,70".replace("\\n","\n");
  };
  try {
    await fetchQuotes(dir,csv,async()=>({value:[{dataHoraCotacao:"2026-12-11 13:00:00",cotacaoCompra:5.2}]}),quoteNow,async()=>{});
    const file = join(dir,"quotes.json");
    const before = await readFile(file,"utf8");
    await assert.rejects(fetchQuotes(dir,async()=>{throw Error("offline");},async()=>{throw Error("offline");},quoteNow,async()=>{}));
    assert.equal(await readFile(file,"utf8"),before);
  } finally { await rm(dir,{recursive:true,force:true}); }
});

test("PTAX retries Olinda before SGS and uses purchase price", async () => {
  const calls = [];
  const result = await collectPtax(async (url, timeout) => {
    calls.push(url);
    assert.equal(timeout,30000);
    if (url.includes("olinda")) throw Error("timeout");
    return [{data:"11/12/2026",valor:"5.2"}];
  },quoteNow,async()=>{});
  assert.equal(calls.length,3);
  assert.ok(calls[0].includes("olinda") && calls[1].includes("olinda") && calls[2].includes("10813"));
  assert.equal(result.source,"BCB SGS 10813");
  const primary = await collectPtax(async()=>({value:[{dataHoraCotacao:"2026-12-11 13:00:00",cotacaoCompra:5.2,cotacaoVenda:5.3}]}),quoteNow,async()=>{});
  assert.equal(primary.value,5.2);
});
test("partial publication omits missing PTAX and preserves prior PTAX on later failure", async () => {
  const dir = await mkdtemp(join(tmpdir(),"odin-partial-"));
  const csv = async (url,timeout) => {
    assert.equal(timeout,60000);
    return "observation_date," + new URL(url).searchParams.get("id") + "\n2026-12-11,70";
  };
  const offline = async()=>{throw Error("offline");};
  const file = join(dir,"quotes.json");
  try {
    await fetchQuotes(dir,csv,offline,quoteNow,async()=>{});
    const partial = JSON.parse(await readFile(file,"utf8"));
    assert.deepEqual(Object.keys(partial.data).sort(),["brent","wti"]);
    await fetchQuotes(dir,csv,async()=>({value:[{dataHoraCotacao:"2026-12-11 13:00:00",cotacaoCompra:5.2}]}),quoteNow,async()=>{});
    const previous = JSON.parse(await readFile(file,"utf8")).data.ptax;
    await fetchQuotes(dir,csv,offline,quoteNow+86400000,async()=>{});
    assert.deepEqual(JSON.parse(await readFile(file,"utf8")).data.ptax,previous);
  } finally { await rm(dir,{recursive:true,force:true}); }
});

for (const [key, fresh, publish] of [["brent",10,14],["wti",10,14],["ptax",4,7]]) {
  const observation = age => ({date:new Date(quoteNow-age*86400000).toISOString().slice(0,10),value:5});
  test(key+" freshness boundary",()=>{
    assert.equal(quoteStatus(key,observation(fresh),"snapshot","fresh",quoteNow),"fresh");
    assert.equal(quoteStatus(key,observation(fresh+1),"snapshot","fresh",quoteNow),"stale");
    assert.equal(quoteStatus(key,observation(0),"snapshot","stale",quoteNow),"stale");
  });
  test(key+" publication boundary",()=>{
    assert.equal(publishableQuotes({[key]:observation(publish)},quoteNow),true);
    assert.equal(publishableQuotes({[key]:observation(publish+1)},quoteNow),false);
  });
}
