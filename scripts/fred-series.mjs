export async function readFred(id, from, fetchText) {
  const url = `https://fred.stlouisfed.org/graph/fredgraph.csv?id=${id}&cosd=${from}`;
  const text = await fetchText(url);
  const [header, ...lines] = text.trim().split(/\r?\n/);
  if (header.split(",")[1]?.trim() !== id) throw new Error("FRED: unexpected CSV header");
  const rows = lines.map(line => line.split(","))
    .filter(([date, value]) => date && value && value !== "." && Number.isFinite(Number(value)))
    .map(([date, value]) => ({ date, value: Number(value) }));
  if (!rows.length) throw new Error("FRED: empty series");
  return rows;
}
