export function climateIntegrity(observed: readonly string[], total: number): "fallback" | "partial" | "complete" {
  const count = new Set(observed).size;
  return count === 0 ? "fallback" : count === total ? "complete" : "partial";
}
