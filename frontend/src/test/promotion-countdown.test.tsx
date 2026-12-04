import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { PromotionCountdown } from "@/components/PromotionCountdown";

/**
 * The countdown is the one piece of customer UI that runs on wall-clock time,
 * so every case pins the clock instead of waiting for real seconds to pass.
 * These lock the two promised scenarios (live expiry, pre-launch start) and the
 * rule that an offer with no deadline never shows a timer.
 */

const NOON = new Date("2026-12-05T12:00:00Z");
const iso = (offsetMs: number) => new Date(NOON.getTime() + offsetMs).toISOString();

const S = 1000;
const M = 60 * S;
const H = 60 * M;
const D = 24 * H;

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(NOON);
});

afterEach(() => {
  vi.useRealTimers();
});

describe("PromotionCountdown for live offers", () => {
  it("shows days, hours, minutes and seconds until the expiry", () => {
    render(<PromotionCountdown is_live ends_at={iso(2 * D + 3 * H + 4 * M + 5 * S)} />);

    expect(screen.getByRole("timer")).toBeInTheDocument();
    expect(screen.getByText("Offer ends in")).toBeInTheDocument();
    expect(screen.getByText("02")).toBeInTheDocument();
    expect(screen.getByText("03")).toBeInTheDocument();
    expect(screen.getByText("04")).toBeInTheDocument();
    expect(screen.getByText("05")).toBeInTheDocument();
    for (const label of ["Days", "Hours", "Minutes", "Seconds"]) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }
  });

  it("ticks every second", () => {
    // 130 seconds left: 00 hours, 02 minutes, 10 seconds.
    render(<PromotionCountdown is_live ends_at={iso(2 * M + 10 * S)} />);
    expect(screen.getByText("10")).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(1 * S);
    });
    expect(screen.getByText("09")).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(10 * S);
    });
    // 119 seconds left, so the minutes block rolls down with the seconds.
    expect(screen.getByText("01")).toBeInTheDocument();
    expect(screen.getByText("59")).toBeInTheDocument();
    expect(screen.queryByText("09")).not.toBeInTheDocument();
  });

  it("drops the days block once less than a day is left", () => {
    render(<PromotionCountdown is_live ends_at={iso(5 * H)} />);

    expect(screen.queryByText("Days")).not.toBeInTheDocument();
    expect(screen.getByText("05")).toBeInTheDocument();
  });

  it("switches to an expired state and reports it once at zero", () => {
    const onExpire = vi.fn();
    render(<PromotionCountdown is_live ends_at={iso(3 * S)} onExpire={onExpire} />);

    act(() => {
      vi.advanceTimersByTime(4 * S);
    });

    expect(screen.getByRole("status")).toHaveTextContent("Offer expired");
    expect(screen.queryByRole("timer")).not.toBeInTheDocument();
    expect(onExpire).toHaveBeenCalledTimes(1);
  });

  it("treats an expiry that already passed as expired, not as a running timer", () => {
    render(<PromotionCountdown is_live ends_at={iso(-1 * H)} />);
    expect(screen.getByRole("status")).toHaveTextContent("Offer expired");
  });

  it("renders nothing when a live offer has no expiry", () => {
    const { container } = render(<PromotionCountdown is_live ends_at={null} />);

    expect(container).toBeEmptyDOMElement();
    expect(screen.queryByRole("timer")).not.toBeInTheDocument();
  });

  it("abbreviates the compact banner row without losing the unit names", () => {
    render(<PromotionCountdown variant="compact" is_live ends_at={iso(2 * D + 5 * M + 30 * S)} />);

    expect(screen.getByText("Offer ends in")).toBeInTheDocument();
    expect(screen.getByText("02")).toBeInTheDocument();
    expect(screen.getByText("05")).toBeInTheDocument();
    expect(screen.getByText("30")).toBeInTheDocument();
    // The visible "m" is decorative, so assistive tech still gets the full word.
    expect(screen.getByText("Minutes")).toHaveClass("sr-only");
  });

  it("flags the last hour as ending soon", () => {
    render(<PromotionCountdown is_live ends_at={iso(30 * M)} />);

    expect(screen.getByText("Ending soon")).toBeInTheDocument();
    expect(screen.queryByText("Offer ends in")).not.toBeInTheDocument();
  });

  it("keeps the wording calm while more than an hour is left", () => {
    render(<PromotionCountdown is_live ends_at={iso(2 * H)} />);

    expect(screen.getByText("Offer ends in")).toBeInTheDocument();
    expect(screen.queryByText("Ending soon")).not.toBeInTheDocument();
  });
});

describe("PromotionCountdown for upcoming offers", () => {
  it("counts down to the start when the offer is not live yet", () => {
    render(<PromotionCountdown is_live={false} starts_at={iso(1 * H + 30 * M)} />);

    expect(screen.getByText("Offer starts in")).toBeInTheDocument();
    expect(screen.getByText("01")).toBeInTheDocument();
    expect(screen.getByText("30")).toBeInTheDocument();
  });

  it("announces the launch when a pre-launch countdown reaches zero", () => {
    const onStart = vi.fn();
    render(<PromotionCountdown is_live={false} starts_at={iso(2 * S)} onStart={onStart} />);

    act(() => {
      vi.advanceTimersByTime(3 * S);
    });

    expect(screen.getByRole("status")).toHaveTextContent("Starts now!");
    expect(onStart).toHaveBeenCalledTimes(1);
  });

  it("stays silent for an unavailable offer whose start already passed", () => {
    // Paused or ended promotions are not live, but they are not upcoming either.
    const { container } = render(
      <PromotionCountdown is_live={false} starts_at={iso(-2 * H)} ends_at={iso(3 * D)} />,
    );

    expect(container).toBeEmptyDOMElement();
  });
});

describe("PromotionCountdown robustness", () => {
  it("ignores timestamps the browser cannot parse", () => {
    const { container } = render(<PromotionCountdown is_live ends_at="not-a-date" />);
    expect(container).toBeEmptyDOMElement();
  });

  it("renders nothing without a schedule at all", () => {
    const { container } = render(<PromotionCountdown is_live />);
    expect(container).toBeEmptyDOMElement();
  });

  it("keeps the ticking out of the accessibility stream", () => {
    render(<PromotionCountdown is_live ends_at={iso(2 * H)} />);

    // role="timer" implies aria-live="off", so digits are read on demand only,
    // while the spoken sentence carries the real deadline.
    expect(screen.getByRole("timer")).toBeInTheDocument();
    expect(
      screen.getByText(/This offer ends on .*2026/i),
    ).toBeInTheDocument();
  });

  it("stops ticking once unmounted", () => {
    const { unmount } = render(<PromotionCountdown is_live ends_at={iso(1 * H)} />);
    const running = vi.getTimerCount();
    expect(running).toBeGreaterThan(0);

    unmount();
    // No orphan interval: a stale timer would keep re-rendering a dead subtree.
    expect(vi.getTimerCount()).toBe(running - 1);
  });
});
