type Visibility = Pick<Document, "visibilityState" | "addEventListener" | "removeEventListener">;

class PollingSession {
  private failures = 0;
  private running = false;
  private stopped = false;
  private timer: ReturnType<typeof setInterval> | undefined;
  private attempt: () => Promise<boolean>;
  private intervalMs: number;
  private visibility: Visibility;

  constructor(attempt: () => Promise<boolean>, intervalMs: number, visibility: Visibility) {
    this.attempt = attempt;
    this.intervalMs = intervalMs;
    this.visibility = visibility;
  }

  private stopTimer() {
    clearInterval(this.timer);
    this.timer = undefined;
  }

  private exhausted() {
    return this.failures >= 2;
  }

  private isVisible() {
    return this.visibility.visibilityState === "visible";
  }

  private canSchedule() {
    return !this.stopped && !this.exhausted() && this.isVisible();
  }

  private canTick() {
    return this.canSchedule() && !this.running;
  }

  private async runAttempt() {
    this.running = true;
    const ok = await Promise.resolve().then(this.attempt).catch(() => false);
    this.running = false;
    this.failures = ok ? 0 : this.failures + 1;
    if (this.exhausted()) this.stopTimer();
  }

  private tick = async () => {
    if (this.canTick()) await this.runAttempt();
  };

  private sync = () => {
    this.stopTimer();
    if (!this.canSchedule()) return;
    void this.tick();
    this.timer = setInterval(this.tick, this.intervalMs);
  };

  start() {
    this.visibility.addEventListener("visibilitychange", this.sync);
    this.sync();
  }

  stop() {
    this.stopped = true;
    this.stopTimer();
    this.visibility.removeEventListener("visibilitychange", this.sync);
  }
}

/** A polling session stops after two consecutive failed cycles. */
export function startPolling(
  attempt: () => Promise<boolean>,
  intervalMs: number,
  visibility: Visibility = document,
) {
  const session = new PollingSession(attempt, intervalMs, visibility);
  session.start();
  return () => session.stop();
}
