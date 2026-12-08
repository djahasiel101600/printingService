import { useEffect, useRef } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Copy, Sparkles, Ticket } from "lucide-react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { toast } from "sonner";

import { AsyncBoundary } from "@/components/AsyncBoundary";
import { PromotionBenefitBadge } from "@/components/PromotionBenefitBadge";
import { PromotionCountdown } from "@/components/PromotionCountdown";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { captureAttribution } from "@/lib/attribution";
import { fetchAllCatalogueProducts } from "@/lib/catalogue";
import { fetchPromotion, recordPromotionView } from "@/lib/promotions";
import { formatPeso } from "@/lib/utils";

export default function OfferPage() {
  const { slug = "" } = useParams();
  const [searchParams] = useSearchParams();
  const recordedFor = useRef<string | null>(null);
  const promotionQuery = useQuery({
    queryKey: ["promotion", slug],
    queryFn: () => fetchPromotion(slug),
    retry: false,
  });
  const productId = promotionQuery.data?.free_product || promotionQuery.data?.eligible_product;
  const productQuery = useQuery({
    queryKey: ["offer-product", slug, productId],
    queryFn: () => fetchAllCatalogueProducts(),
    enabled: !!productId,
    retry: false,
  });
  const product = (productQuery.data ?? []).find((item) => item.id === productId);

  useEffect(() => {
    if (!promotionQuery.data || recordedFor.current === slug) return;
    const attribution = captureAttribution(searchParams);
    recordedFor.current = slug;
    void recordPromotionView(slug, attribution.signup_utm).catch(() => undefined);
  }, [promotionQuery.data, searchParams, slug]);

  const promotion = promotionQuery.data;
  // Only codes the admin published reach this page; a code-required offer with an
  // empty list means every code for it is private and must arrive some other way.
  const publicCodes = promotion?.public_codes ?? [];
  const redeemCode = promotion?.requires_code ? publicCodes[0] : undefined;

  const orderParams = new URLSearchParams({ mode: "catalogue" });
  if (product) orderParams.set("product", String(product.id));
  orderParams.set("promotion", slug);
  // Checkout already reads `?code=`, so carrying it here means the discount lands on
  // the order without the customer copying anything.
  if (redeemCode) orderParams.set("code", redeemCode);

  function copyCode(code: string) {
    if (!navigator.clipboard) {
      toast.error("This browser cannot copy for you — select the code and copy it manually.");
      return;
    }
    navigator.clipboard
      .writeText(code)
      .then(() => toast.success("Code copied."))
      .catch(() => toast.error("Couldn't copy the code — select it and copy manually."));
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <AsyncBoundary isLoading={promotionQuery.isLoading} error={promotionQuery.error} onRetry={() => promotionQuery.refetch()}>
        {promotion && (
          <Card className="overflow-hidden border-primary/40 shadow-lg">
            <div className="brand-gradient px-6 py-10 text-primary-foreground sm:px-10">
              <p className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wide"><Sparkles className="h-4 w-4" aria-hidden="true" /> Limited-time offer</p>
              {/* Spells out the giveaway for Buy 1 Take 1; nothing for other benefits. */}
              <PromotionBenefitBadge
                benefit_type={promotion.benefit_type}
                b1t1_quantity_threshold={promotion.b1t1_quantity_threshold}
                className="mt-3"
              />
              <h1 className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl">{promotion.landing_title || promotion.name}</h1>
              <p className="mt-4 max-w-2xl whitespace-pre-line text-primary-foreground/90">{promotion.landing_message || promotion.description}</p>
              {/* Live offers tick down to their expiry; pre-launch ones tick up to
                  their start. Renders nothing when there is no deadline. */}
              <PromotionCountdown
                variant="panel"
                starts_at={promotion.starts_at}
                ends_at={promotion.ends_at}
                is_live={promotion.is_live}
                className="mt-6"
              />
            </div>
            <CardContent className="space-y-6 p-6 sm:p-10">
              {!promotion.is_live && (
                <p className="rounded-xl bg-muted p-3 text-sm font-medium">
                  {promotion.starts_at && Date.parse(promotion.starts_at) > Date.now()
                    ? "This offer has not opened yet. Use the countdown above to see when it goes live."
                    : "This offer is no longer active."}
                </p>
              )}
              {product && (
                <div className="flex flex-col gap-5 rounded-xl border sm:flex-row sm:items-center">
                  {product.cover_image_url && <img src={product.cover_image_url} alt={`${product.name} cover photo`} className="h-44 w-full rounded-t-xl object-cover sm:h-32 sm:w-40 sm:rounded-l-xl sm:rounded-tr-none" />}
                  <div className="flex-1 p-5 sm:p-0 sm:pr-5">
                    <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Featured product</p>
                    <h2 className="mt-1 text-xl font-semibold">{product.name}</h2>
                    <p className="mt-1 text-sm text-muted-foreground">Regular price {formatPeso(product.price_peso)} per {product.unit_label}</p>
                  </div>
                </div>
              )}
              {promotion.requires_code && (
                publicCodes.length > 0 ? (
                  <div className="rounded-xl border border-primary/30 bg-primary/5 p-4">
                    <p className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-primary"><Ticket className="h-4 w-4" aria-hidden="true" /> Your promo code</p>
                    <div className="mt-3 flex flex-wrap items-center gap-3">
                      <p className="rounded-lg bg-background px-4 py-2 font-mono text-xl font-bold tracking-[0.2em] text-foreground ring-1 ring-primary/30">{publicCodes[0]}</p>
                      <Button type="button" variant="outline" size="sm" onClick={() => copyCode(publicCodes[0])}><Copy className="mr-1 h-4 w-4" aria-hidden="true" /> Copy code</Button>
                    </div>
                    <p className="mt-3 text-sm text-muted-foreground">We fill this in for you when you continue below — you only need it if you change the offer or type a different code.</p>
                    {publicCodes.length > 1 && <p className="mt-1 text-xs text-muted-foreground">This offer also accepts {publicCodes.slice(1).join(", ")}.</p>}
                  </div>
                ) : (
                  <p className="rounded-xl bg-muted p-3 text-sm font-medium">This offer needs a code. We are not allowed to show it here, so use the one from the post, message or receipt that sent you.</p>
                )
              )}
              {promotion.terms_text && <div className="text-sm text-muted-foreground"><h2 className="font-semibold text-foreground">Offer details</h2><p className="mt-2 whitespace-pre-line">{promotion.terms_text}</p></div>}
              {promotion.is_live ? (
                <Button asChild size="lg" className="w-full">
                  <Link to={`/order?${orderParams.toString()}`}>{promotion.cta_label || "Claim this offer"} <ArrowRight className="ml-2 h-4 w-4" aria-hidden="true" /></Link>
                </Button>
              ) : (
                <Button size="lg" className="w-full" disabled>Offer unavailable</Button>
              )}
              {promotion.requires_email_verified && <p className="text-center text-xs text-muted-foreground">A verified account email is required to use this offer.</p>}
            </CardContent>
          </Card>
        )}
      </AsyncBoundary>
    </div>
  );
}
