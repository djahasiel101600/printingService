import { cn } from "@/lib/utils";

/**
 * The shop's logo, taken from the supplied artwork in `public/logo.png`.
 *
 * The artwork has a transparent background and is drawn in navy ink, so on the
 * blue `brand-gradient` surfaces (and in a dark browser tab strip) the ink has
 * nowhere to stand out — the logo simply disappears into its own background.
 * That is the only reason this component exists: it makes the choice explicit
 * instead of leaving each page to remember it.
 *
 *   tone="auto"      artwork alone — for white or pale-blue surfaces
 *   tone="on-brand"  artwork on an opaque white plate — for brand-gradient
 *
 * `tools/gen-brand-assets.py` regenerates the files below from the master, so
 * the intrinsic sizes recorded here are exactly the ones that script writes.
 * Declaring them lets the browser reserve the space before the image decodes,
 * which keeps the header from jumping as it loads.
 */
const ARTWORK = {
  /** Glyph above the wordmark: the full lockup, for the large placements. */
  lockup: { src: "/brand/logo.png", width: 640, height: 400 },
  /** The printer glyph alone, for slots too short to fit a lockup. */
  mark: { src: "/brand/logo-mark.png", width: 616, height: 256 },
} as const;

type BrandVariant = keyof typeof ARTWORK;
type BrandTone = "auto" | "on-brand";

interface BrandLogoProps {
  variant?: BrandVariant;
  tone?: BrandTone;
  /** Rendered height in CSS pixels; the width follows the artwork's own ratio. */
  height?: number;
  /**
   * Alternative text. Defaults to the brand name, because on its own the logo
   * is the name. Pass "" where a wordmark is written next to it, so screen
   * readers hear "PrintEasy" once rather than twice.
   */
  label?: string;
  className?: string;
}

export function BrandLogo({
  variant = "lockup",
  tone = "auto",
  height = 40,
  label = "PrintEasy",
  className,
}: BrandLogoProps) {
  const art = ARTWORK[variant];

  const image = (
    <img
      src={art.src}
      alt={label}
      width={art.width}
      height={art.height}
      style={{ height }}
      draggable={false}
      // w-auto + the width/height attributes = the ratio the browser scales by.
      className="block w-auto max-w-full"
    />
  );

  if (tone === "auto") return <span className={cn("inline-flex", className)}>{image}</span>;

  return (
    <span
      className={cn(
        "inline-flex items-center justify-center rounded-xl bg-white p-1.5 shadow-brand",
        className,
      )}
    >
      {image}
    </span>
  );
}

export default BrandLogo;
