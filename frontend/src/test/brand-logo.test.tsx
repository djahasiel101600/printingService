import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import BrandLogo from "@/components/BrandLogo";

/**
 * The artwork in public/logo.png is navy ink on a transparent ground, so on the
 * blue brand band it has nothing to stand against and reads as an empty gap.
 * These tests pin the one rule that prevents that: a logo placed on a brand
 * surface arrives on an opaque plate, and a logo placed on paper does not.
 */

const plateClass = () =>
  screen.getByRole("img").parentElement?.className ?? "";

describe("BrandLogo", () => {
  it("serves the full lockup by default", () => {
    render(<BrandLogo />);

    expect(screen.getByRole("img", { name: "PrintEasy" })).toHaveAttribute(
      "src",
      "/brand/logo.png",
    );
  });

  it("serves the glyph alone for the slots a lockup cannot fit", () => {
    render(<BrandLogo variant="mark" />);

    expect(screen.getByRole("img")).toHaveAttribute(
      "src",
      "/brand/logo-mark.png",
    );
  });

  it("carries the brand name as its accessible text when it stands alone", () => {
    render(<BrandLogo />);

    expect(screen.getByRole("img", { name: "PrintEasy" })).toBeInTheDocument();
  });

  it("goes decorative next to a written wordmark, so the name is read once", () => {
    render(<BrandLogo label="" />);

    expect(screen.getByRole("presentation")).toHaveAttribute("alt", "");
  });

  it("plates the artwork on brand surfaces so it cannot camouflage", () => {
    render(<BrandLogo tone="on-brand" />);

    expect(plateClass()).toContain("bg-white");
  });

  it("leaves the artwork unplated on paper, where the ground is already white", () => {
    render(<BrandLogo tone="auto" />);

    expect(plateClass()).not.toContain("bg-white");
  });

  it("sizes by height and keeps the artwork's own ratio", () => {
    render(<BrandLogo height={40} />);

    const img = screen.getByRole("img");
    expect(img).toHaveStyle({ height: "40px" });
    // The intrinsic pair is what the browser scales the width from, so it has to
    // stay the ratio tools/gen-brand-assets.py actually writes.
    expect(Number(img.getAttribute("width")) / Number(img.getAttribute("height"))).toBeCloseTo(
      640 / 400,
      3,
    );
  });
});
