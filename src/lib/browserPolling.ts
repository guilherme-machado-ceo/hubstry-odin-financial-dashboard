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
  const exhausted = () => failures >= 2;
  const isVisible = () => visibility.visibilityState === "visible";
  const canSchedule = () => !stopped && !exhausted() && isVisible();
  const canTick = () => canSchedule() && !running;
  async function runAttempt() {
    running = true;
    const ok = await Promise.resolve().then(attempt).catch(() => false);
    running = false;
    failures = ok ? 0 : failures + 1;
    if (exhausted()) stopTimer();
  }
  async function tick() {
    if (canTick()) await runAttempt();
  }
  function sync() {
    stopTimer();
    if (!canSchedule()) return;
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
