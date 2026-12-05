import { Check, Gift, Loader2, RefreshCw } from "lucide-react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import QuoteBreakdown from "@/components/QuoteBreakdown";
import { b1t1DeliveryNote } from "@/components/PromotionBenefitBadge";
import { apiErrorMessage } from "@/lib/api";
import { describeCriteria, mergeCriteria } from "@/lib/criteria";
import type { CatalogueProduct, Promotion, Quote } from "@/lib/types";
import { cn } from "@/lib/utils";
import { formatPeso } from "@/lib/utils";

export interface CatalogueOrderErrors {
  product?: string;
  quantity?: string;
  quote?: string;
  /** Merged product/promotion requirements the current upload violates. */
  criteria?: string;
}

interface CatalogueOrderFieldsProps {
  products: CatalogueProduct[];
  isLoading: boolean;
  loadError: unknown;
  onRetryProducts: () => void;
  productId: string;
  quantity: string;
  instructions: string;
  errors?: CatalogueOrderErrors;
  quote: Quote | null;
  quoteLoading: boolean;
  quoteError: unknown;
  onRetryQuote: () => void;
  onProductChange: (id: string) => void;
  onQuantityChange: (quantity: string) => void;
  onInstructionsChange: (instructions: string) => void;
  /** Promotion currently applied to the order, for combined requirement hints. */
  appliedPromotion?: Promotion | null;
}

/** Fixed-price service selection used by both guest and admin order creation. */
export default function CatalogueOrderFields({
  products,
  isLoading,
  loadError,
  onRetryProducts,
  productId,
  quantity,
  instructions,
  errors,
  quote,
  quoteLoading,
  quoteError,
  onRetryQuote,
  onProductChange,
  onQuantityChange,
  onInstructionsChange,
  appliedPromotion = null,
}: CatalogueOrderFieldsProps) {
  const product = products.find((item) => String(item.id) === productId);
  let requirementHints: string[] = [];
  if (product) {
    try {
      requirementHints = describeCriteria(
        mergeCriteria(product.validation_criteria ?? [], appliedPromotion?.validation_criteria ?? []),
      );
    } catch {
      // Product/promotion file-type rules conflict; the quote call surfaces the
      // server message, so the hint block simply stays hidden here.
      requirementHints = [];
    }
  }
  // Free pieces the applied Buy 1 Take 1 offer adds to this quantity ("" when none).
  const b1t1Note = b1t1DeliveryNote(quote, product?.unit_label);

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2.5">
          <span
            aria-hidden="true"
            className="brand-gradient flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold text-primary-foreground shadow-brand"
          >
            1
          </span>
          Choose a catalogue service
        </CardTitle>
        <CardDescription>
          Pick a fixed-price service and the number of finished pieces you need.
          The shop prepares the final layout from your source file.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        {isLoading ? (
          <div className="space-y-3" aria-label="Loading catalogue services">
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-20 w-full" />
          </div>
        ) : loadError ? (
          <Alert variant="destructive">
            <AlertDescription className="flex flex-wrap items-center justify-between gap-3">
              <span>We couldn&apos;t load the catalogue. Please try again.</span>
              <Button type="button" variant="outline" size="sm" onClick={onRetryProducts}>
                <RefreshCw className="mr-2 h-4 w-4" aria-hidden="true" />
                Try again
              </Button>
            </AlertDescription>
          </Alert>
        ) : products.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No catalogue services are available right now. You can still place a custom print order.
          </p>
        ) : (
          <>
            <div className="space-y-1.5">
              <Label htmlFor="catalogue-product">Service</Label>
              <Select
                value={productId}
                onValueChange={onProductChange}
                disabled={isLoading}
              >
                <SelectTrigger
                  id="catalogue-product"
                  aria-invalid={!!errors?.product}
                  aria-describedby={errors?.product ? "catalogue-product-error" : undefined}
                  className={cn(errors?.product && "border-destructive")}
                >
                  <SelectValue placeholder="Choose a service" />
                </SelectTrigger>
                <SelectContent>
                  {products.map((item) => (
                    <SelectItem key={item.id} value={String(item.id)}>
                      {item.name} — {formatPeso(item.price_peso)}/{item.unit_label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              {errors?.product && (
                <p id="catalogue-product-error" role="alert" className="text-sm text-destructive">
                  {errors.product}
                </p>
              )}
            </div>

            {product && (
              <div className="brand-wash rounded-xl border border-primary/15 p-3 text-sm sm:p-4">
                <div className="flex flex-col gap-3 sm:flex-row">
                  {product.cover_image_url && (
                    <img
                      src={product.cover_image_url}
                      alt={`${product.name} cover photo`}
                      loading="lazy"
                      decoding="async"
                      className="h-32 w-full rounded-lg object-cover shadow-card sm:h-24 sm:w-32 sm:shrink-0"
                    />
                  )}
                  <div className="min-w-0 flex-1 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="font-bold">{product.name}</p>
                      <span className="pill-soft">{product.category}</span>
                    </div>
                    {product.description && (
                      <p className="text-muted-foreground">{product.description}</p>
                    )}
                    <p className="font-semibold text-primary">
                      {formatPeso(product.price_peso)} per {product.unit_label}
                    </p>
                    {product.instructions && (
                      <Alert variant="brand">
                        <AlertDescription className="whitespace-pre-line">
                          {product.instructions}
                        </AlertDescription>
                      </Alert>
                    )}
                    {requirementHints.length > 0 && (
                      <Alert variant="brand">
                        <AlertDescription>
                          <p className="font-bold text-primary">
                            Before placing this order you must:
                          </p>
                          {/* Ticked like the artwork's claim strip, so each
                              requirement reads as a box to check off. */}
                          <ul className="mt-2 space-y-1.5">
                            {requirementHints.map((hint) => (
                              <li key={hint} className="flex items-start gap-2">
                                <span
                                  aria-hidden="true"
                                  className="feature-check mt-0.5 h-4 w-4"
                                >
                                  <Check className="h-2.5 w-2.5" />
                                </span>
                                {hint}
                              </li>
                            ))}
                          </ul>
                        </AlertDescription>
                      </Alert>
                    )}
                  </div>
                </div>
              </div>
            )}

            <div className="space-y-1.5">
              <Label htmlFor="catalogue-quantity">Quantity</Label>
              <Input
                id="catalogue-quantity"
                type="number"
                inputMode="numeric"
                min={product?.min_quantity ?? 1}
                max={product?.max_quantity ?? undefined}
                step={1}
                value={quantity}
                onChange={(event) => onQuantityChange(event.target.value)}
                disabled={!product}
                aria-invalid={!!errors?.quantity}
                aria-describedby={errors?.quantity ? "catalogue-quantity-error" : undefined}
                className={cn("max-w-40", errors?.quantity && "border-destructive")}
              />
              <p className="text-xs text-muted-foreground">
                {product
                  ? product.max_quantity === null
                    ? `At least ${product.min_quantity} ${product.unit_label}${product.min_quantity === 1 ? "" : "s"}.`
                    : `${product.min_quantity}–${product.max_quantity} ${product.unit_label}s.`
                  : "Choose a service to set the quantity."}
              </p>
              {/* The gifted pieces come from the server-side quote, so the note can
                  only appear once the fixed price has loaded for this quantity. */}
              {b1t1Note && (
                <p className="flex items-start gap-1.5 text-xs font-semibold text-success">
                  <Gift className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  {b1t1Note}
                </p>
              )}
              {errors?.quantity && (
                <p id="catalogue-quantity-error" role="alert" className="text-sm text-destructive">
                  {errors.quantity}
                </p>
              )}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="catalogue-instructions">Notes for the shop (optional)</Label>
              <Textarea
                id="catalogue-instructions"
                value={instructions}
                onChange={(event) => onInstructionsChange(event.target.value)}
                placeholder="Anything the shop should know about your source file"
                rows={3}
              />
            </div>

            <div className="brand-wash rounded-xl border border-primary/15 p-3 sm:p-4" aria-live="polite">
              {quoteLoading ? (
                <p className="flex items-center gap-2 text-sm text-muted-foreground">
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  Calculating the fixed price…
                </p>
              ) : quoteError ? (
                <div className="space-y-2">
                  <p role="alert" className="text-sm text-destructive">
                    {apiErrorMessage(quoteError)}
                  </p>
                  <Button type="button" variant="outline" size="sm" onClick={onRetryQuote}>
                    <RefreshCw className="mr-2 h-4 w-4" aria-hidden="true" />
                    Try again
                  </Button>
                </div>
              ) : quote ? (
                <div className="space-y-3">
                  <QuoteBreakdown
                    lines={quote.lines}
                    title="Fixed price"
                    bonusQuantity={quote.bonus_quantity ?? 0}
                  />
                  <div className="flex items-center justify-between gap-3 border-t pt-3">
                    <span className="text-sm font-medium">Fixed total</span>
                    <span className="text-lg font-extrabold tabular-nums text-primary">
                      {formatPeso(quote.subtotal_peso)}
                    </span>
                  </div>
                </div>
              ) : (
                <p className="text-sm text-muted-foreground">
                  Choose a service and enter a valid quantity to see the fixed price.
                </p>
              )}
              {errors?.quote && (
                <p role="alert" className="mt-2 text-sm text-destructive">
                  {errors.quote}
                </p>
              )}
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
