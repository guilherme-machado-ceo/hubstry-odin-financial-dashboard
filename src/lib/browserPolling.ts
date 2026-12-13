/** A polling session stops after two consecutive failed cycles. */
export function startPolling(
  attempt: () => Promise<boolean>,
  intervalMs: number,
  visibility: Pick<Document, "visibilityState" | "addEventListener" | "removeEventListener"> = document,
) {
  let failures = 0;
  let running = false;
  let stopped = false;
  let timer: ReturnType<typeof setInterval> | undefined;
  function stopTimer() {
    clearInterval(timer);
    timer = undefined;
  }
  async function tick() {
    if (stopped || running || failures >= 2) return;
    if (visibility.visibilityState !== "visible") return;
    running = true;
    const ok = await Promise.resolve().then(attempt).catch(() => false);
    running = false;
    failures = ok ? 0 : failures + 1;
    if (failures >= 2) stopTimer();
  }
  function sync() {
    stopTimer();
    if (stopped || failures >= 2) return;
    if (visibility.visibilityState !== "visible") return;
    void tick();
    timer = setInterval(tick, intervalMs);
  }
  visibility.addEventListener("visibilitychange", sync);
  sync();
  return () => {
    stopped = true;
    stopTimer();
    visibility.removeEventListener("visibilitychange", sync);
  };
}
