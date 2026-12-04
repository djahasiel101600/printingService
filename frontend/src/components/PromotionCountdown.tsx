import { useEffect, useMemo, useState } from "react";
import { Clock, Flame, PartyPopper } from "lucide-react";

import { cn } from "@/lib/utils";

/** The timer only needs second resolution, so one tick per second is enough. */
const TICK_MS = 1000;
/** Inside this window the offer turns urgent (gold accent + a soft pulse). */
const URGENCY_MS = 60 * 60 * 1000;

interface CountdownTarget {
  /** "ends" counts a live offer down to its expiry, "starts" counts up to launch. */
  mode: "ends" | "starts";
  timestamp: number;
}

interface Remaining {
  days: number;
  hours: number;
  minutes: number;
  seconds: number;
  /** Milliseconds left, so the UI can tell "almost over" from "ages away". */
  total: number;
}

/** Split a millisecond span into display units. Never goes negative. */
function breakdown(ms: number): Remaining {
  const total = Math.max(0, ms);
  const seconds = Math.floor(total / 1000);
  return {
    days: Math.floor(seconds / 86400),
    hours: Math.floor(seconds / 3600) % 24,
    minutes: Math.floor(seconds / 60) % 60,
    seconds: seconds % 60,
    total,
  };
}

/**
 * Decide what to count down to, mirroring the backend's own `is_live` rule
 * (`status == active && starts_at <= now < ends_at`):
 *
 * - live with an expiry  -> count down to `ends_at`;
 * - not live, starts later -> count down to `starts_at` (pre-launch teaser);
 * - anything else -> nothing. An offer without `ends_at` has no deadline to
 *   advertise, and an offer that is unavailable for a reason other than the
 *   schedule (paused, ended) must not claim it is about to start.
 *
 * `nowMs` is the mount time rather than the ticking clock on purpose: the
 * result is memoised on the props, so the interval never restarts itself.
 */
function resolveTarget(
  {
    starts_at,
    ends_at,
    is_live,
  }: {
    starts_at?: string | null;
    ends_at?: string | null;
    is_live?: boolean;
  },
  nowMs: number,
): CountdownTarget | null {
  const asTime = (value?: string | null) => {
    if (!value) return null;
    const parsed = Date.parse(value);
    return Number.isNaN(parsed) ? null : parsed;
  };

  if (is_live) {
    const ends = asTime(ends_at);
    return ends === null ? null : { mode: "ends", timestamp: ends };
  }

  const starts = asTime(starts_at);
  if (starts === null || starts <= nowMs) return null;
  return { mode: "starts", timestamp: starts };
}

const pad = (value: number) => String(value).padStart(2, "0");

export interface PromotionCountdownProps {
  /** ISO timestamp from the API. Null means "already available". */
  starts_at?: string | null;
  /** ISO timestamp from the API. Null means "never expires", so no timer shows. */
  ends_at?: string | null;
  /** Backend-computed live flag: status active and inside the schedule window. */
  is_live?: boolean;
  /** "panel" for hero-sized blocks, "compact" for banner rows. */
  variant?: "panel" | "compact";
  /** Which surface the timer sits on; both are brand blue today. */
  tone?: "onBrand" | "onLight";
  className?: string;
  /** Fired once when a live offer's countdown runs out. */
  onExpire?: () => void;
  /** Fired once when a pre-launch countdown opens the offer. */
  onStart?: () => void;
}

/**
 * Ticking urgency timer for a promotion.
 *
 * The visible digits sit in `role="timer"`, whose implicit `aria-live` is
 * "off", so a screen reader is not interrupted every second. A single
 * spoken sentence with the absolute deadline is provided instead, and the
 * zero-crossing switches to `role="status"` so the change is announced once.
 */
export function PromotionCountdown({
  starts_at,
  ends_at,
  is_live,
  variant = "panel",
  tone = "onBrand",
  className,
  onExpire,
  onStart,
}: PromotionCountdownProps) {
  // Frozen at mount so the memoised target (and therefore the interval) is stable.
  const [mountedAt] = useState(() => Date.now());
  const target = useMemo(
    () => resolveTarget({ starts_at, ends_at, is_live }, mountedAt),
    [starts_at, ends_at, is_live, mountedAt],
  );

  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (!target) return;
    const tick = () => setNow(Date.now());
    tick();
    const id = window.setInterval(tick, TICK_MS);
    return () => window.clearInterval(id);
  }, [target]);

  const remaining = target ? breakdown(target.timestamp - now) : null;
  const elapsed = !!remaining && remaining.total <= 0;

  // Fire the hand-off callback exactly once per countdown, and arm it again if
  // the component is pointed at a different deadline.
  const [notifiedFor, setNotifiedFor] = useState<number | null>(null);
  useEffect(() => {
    if (!target || !elapsed || notifiedFor === target.timestamp) return;
    setNotifiedFor(target.timestamp);
    if (target.mode === "ends") onExpire?.();
    else onStart?.();
  }, [target, elapsed, notifiedFor, onExpire, onStart]);

  if (!target || !remaining) return null;

  const onBlock =
    tone === "onBrand"
      ? "bg-white/15 text-white ring-1 ring-white/25"
      : "bg-primary/10 text-primary ring-1 ring-primary/15";
  const onBlockLabel =
    tone === "onBrand" ? "text-white/70" : "text-muted-foreground";
  const onHeading = tone === "onBrand" ? "text-white/85" : "text-muted-foreground";

  if (elapsed) {
    const expired = target.mode === "ends";
    return (
      <div
        role="status"
        aria-live="polite"
        className={cn(
          "flex items-center gap-2 text-sm font-bold",
          tone === "onBrand" ? "text-white" : "text-foreground",
          className,
        )}
      >
        <span className={cn("flex h-7 w-7 shrink-0 items-center justify-center rounded-full", onBlock)}>
          {expired ? (
            <Clock className="h-4 w-4" aria-hidden="true" />
          ) : (
            <PartyPopper className="h-4 w-4" aria-hidden="true" />
          )}
        </span>
        {expired ? "Offer expired" : "Starts now!"}
      </div>
    );
  }

  const units = [
    // A "00 Days" block on a 3-hour offer is noise, so days only earn a slot
    // once there is at least one of them left.
    { label: "Days", short: "d", value: remaining.days, show: remaining.days > 0 },
    { label: "Hours", short: "h", value: remaining.hours, show: true },
    { label: "Minutes", short: "m", value: remaining.minutes, show: true },
    { label: "Seconds", short: "s", value: remaining.seconds, show: true },
  ].filter((unit) => unit.show);

  const urgent = target.mode === "ends" && remaining.total < URGENCY_MS;
  const heading = target.mode === "ends" ? "Offer ends in" : "Offer starts in";
  const absolute = new Date(target.timestamp).toLocaleString("en-PH", {
    dateStyle: "full",
    timeStyle: "short",
  });

  return (
    <div
      className={cn(
        variant === "panel" ? "space-y-2" : "flex flex-wrap items-center gap-2",
        className,
      )}
    >
      <p
        className={cn(
          "flex items-center gap-1.5 font-semibold uppercase tracking-wide",
          variant === "panel" ? "text-xs" : "text-[11px]",
          urgent ? "text-gold" : onHeading,
        )}
      >
        {urgent ? (
          <Flame className="h-3.5 w-3.5" aria-hidden="true" />
        ) : (
          <Clock className="h-3.5 w-3.5" aria-hidden="true" />
        )}
        {urgent && target.mode === "ends" ? "Ending soon" : heading}
      </p>

      {/* role="timer" keeps the ticking out of the screen-reader stream. */}
      <div
        role="timer"
        aria-label={
          target.mode === "ends"
            ? "Time remaining before this offer ends"
            : "Time remaining before this offer starts"
        }
        className="flex items-end gap-1.5 sm:gap-2"
      >
        {units.map((unit) => {
          // Gold marks the fastest-moving digit: decorative urgency, never a status.
          const isSeconds = unit.label === "Seconds";
          return (
            <div
              key={unit.label}
              className={cn(
                "flex flex-col items-center rounded-xl",
                onBlock,
                isSeconds && "bg-gold text-gold-foreground ring-gold/40",
                isSeconds && urgent && "motion-safe:animate-pulse",
                variant === "panel" ? "min-w-[3.5rem] px-3 py-2 sm:min-w-[4rem]" : "min-w-[2.5rem] px-2 py-1",
              )}
            >
              <span
                className={cn(
                  "font-extrabold leading-none tabular-nums",
                  variant === "panel" ? "text-2xl sm:text-3xl" : "text-base",
                )}
              >
                {pad(unit.value)}
              </span>
              <span
                className={cn(
                  "mt-1 font-semibold uppercase tracking-wide",
                  variant === "panel" ? "text-[10px]" : "text-[9px]",
                  isSeconds ? "text-gold-foreground/80" : onBlockLabel,
                )}
              >
                {/* Compact rows show "d/h/m/s" but still speak the full unit. */}
                {variant === "panel" ? (
                  unit.label
                ) : (
                  <>
                    <span aria-hidden="true">{unit.short}</span>
                    <span className="sr-only">{unit.label}</span>
                  </>
                )}
              </span>
            </div>
          );
        })}
      </div>

      <p className="sr-only">
        {target.mode === "ends" ? "This offer ends on " : "This offer starts on "}
        {absolute}.
      </p>
    </div>
  );
}

export default PromotionCountdown;
