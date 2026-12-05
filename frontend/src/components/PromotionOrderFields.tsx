import { CheckCircle2, Loader2, Tag, X } from "lucide-react";
import { Link } from "react-router-dom";

import { useAuth } from "@/components/auth";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { PromotionBenefitBadge } from "@/components/PromotionBenefitBadge";
import { apiErrorMessage } from "@/lib/api";
import type { Quote } from "@/lib/types";
import { formatPeso } from "@/lib/utils";

interface PromotionOrderFieldsProps {
  promotion: string;
  code: string;
  quote: Quote | null;
  quoteLoading: boolean;
  quoteError: unknown;
  onPromotionChange: (value: string) => void;
  onCodeChange: (value: string) => void;
}

export default function PromotionOrderFields({
  promotion,
  code,
  quote,
  quoteLoading,
  quoteError,
  onPromotionChange,
  onCodeChange,
}: PromotionOrderFieldsProps) {
  const { user } = useAuth();
  const applied = quote?.applied_promotions ?? [];
  const errorMessage = quoteError ? apiErrorMessage(quoteError) : "";
  const needsVerification = /verif/i.test(errorMessage);

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base"><Tag className="h-4 w-4 text-primary" aria-hidden="true" /> Promotion code</CardTitle>
        <CardDescription>Enter a code from our Facebook page or current offer. The discount updates your price automatically.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="space-y-2">
          <Label htmlFor="promotion-code">Code (optional)</Label>
          <div className="flex gap-2">
            <Input
              id="promotion-code"
              value={code}
              onChange={(event) => onCodeChange(event.target.value.toUpperCase().replace(/\s/g, ""))}
              placeholder="Enter promo code"
              autoComplete="off"
              autoCapitalize="characters"
              maxLength={32}
            />
            {(code || promotion) && (
              <Button type="button" variant="outline" onClick={() => { onCodeChange(""); onPromotionChange(""); }} aria-label="Remove promotion">
                <X className="h-4 w-4" aria-hidden="true" />
              </Button>
            )}
          </div>
        </div>
        {(promotion || code) && quoteLoading && <p className="flex items-center gap-2 text-sm text-muted-foreground" aria-live="polite"><Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> Checking promotion…</p>}
        {(promotion || code) && !!quoteError && (
          <Alert variant="destructive">
            <AlertDescription>
              {errorMessage}
              {needsVerification && user && (
                <> <Link to="/verify-email" className="font-semibold underline">Verify your email</Link> to use this offer.</>
              )}
              {needsVerification && !user && (
                <> <Link to="/register" className="font-semibold underline">Create and verify an account</Link> to use this offer.</>
              )}
            </AlertDescription>
          </Alert>
        )}
        {applied.length > 0 && (
          <div className="space-y-2 rounded-xl border border-success/30 bg-success/5 p-3 text-sm">
            {applied.map((item) => (
              <div key={item.id} className="flex items-start justify-between gap-3">
                <span className="flex items-start gap-2"><CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-success" aria-hidden="true" /><span><span className="font-medium text-foreground">{item.name}</span><span className="block text-xs text-muted-foreground">Promotion applied</span><PromotionBenefitBadge benefit_type={item.benefit_type} b1t1_quantity_threshold={item.b1t1_quantity_threshold} free_units={item.free_units} className="mt-1.5" /></span></span>
                <span className="shrink-0 font-semibold text-success">−{formatPeso(item.discount_peso)}</span>
              </div>
            ))}
            {quote && quote.subtotal_peso === 0 && <p className="border-t border-success/25 pt-2 font-medium text-success">This order is free. No online payment is required.</p>}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
