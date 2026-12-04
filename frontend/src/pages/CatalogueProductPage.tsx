import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, CheckCircle2 } from "lucide-react";
import { Link, useParams } from "react-router-dom";

import { AsyncBoundary } from "@/components/AsyncBoundary";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { fetchCatalogueProduct } from "@/lib/catalogue";
import { colorModeLabel, paperSizeLabel, paperTypeLabel, qualityLabel, sidesLabel } from "@/lib/constants";
import { formatPeso } from "@/lib/utils";

export default function CatalogueProductPage() {
  const { slug = "" } = useParams();
  const query = useQuery({
    queryKey: ["catalogue-product", slug],
    queryFn: () => fetchCatalogueProduct(slug),
    retry: false,
  });
  const product = query.data;
  const spec = product?.default_spec;

  return (
    <div className="space-y-6">
      <Button asChild variant="ghost" size="sm" className="-ml-3">
        <Link to="/catalogue"><ArrowLeft className="mr-2 h-4 w-4" aria-hidden="true" /> Back to catalogue</Link>
      </Button>
      <AsyncBoundary isLoading={query.isLoading} error={query.error} onRetry={() => query.refetch()}>
        {product && (
          <div className="grid gap-8 lg:grid-cols-[1.1fr_0.9fr]">
            <Card className="overflow-hidden border-primary/10 shadow-brand">
              {product.cover_image_url ? (
                <img src={product.cover_image_url} alt={`${product.name} cover photo`} className="aspect-[4/3] w-full object-cover" />
              ) : (
                <div className="brand-wash flex aspect-[4/3] items-center justify-center text-primary/40" aria-hidden="true"><CheckCircle2 className="h-16 w-16" /></div>
              )}
              <CardContent className="space-y-4 p-6">
                <div>
                  <span className="pill-soft">{product.category}</span>
                  <h1 className="mt-3 text-3xl font-extrabold tracking-tight">{product.name}</h1>
                </div>
                {product.description && <p className="leading-relaxed text-muted-foreground">{product.description}</p>}
                {product.instructions && (
                  <div className="brand-wash rounded-xl border border-primary/25 p-4">
                    <h2 className="text-sm font-bold text-primary">Before you order</h2>
                    <p className="mt-1 whitespace-pre-line text-sm text-muted-foreground">{product.instructions}</p>
                  </div>
                )}
              </CardContent>
            </Card>
            <Card className="h-fit overflow-hidden lg:sticky lg:top-20">
              {/* The price lives on the shop's blue band, exactly as on the
                  counter card: gold figure, white labels. */}
              <div className="brand-gradient px-6 py-5 text-primary-foreground">
                <p className="text-xs font-semibold uppercase tracking-wide text-white/80">Fixed price</p>
                <p className="mt-1 text-4xl font-extrabold tabular-nums text-gold">
                  {formatPeso(product.price_peso)}
                  <span className="ml-2 text-base font-normal text-white/85">per {product.unit_label}</span>
                </p>
                <p className="mt-2 text-sm text-white/85">
                  Quantity: {product.min_quantity}{product.max_quantity ? `–${product.max_quantity}` : "+"} {product.unit_label}{product.max_quantity ? "s" : ""}
                </p>
              </div>
              <CardContent className="space-y-6 p-6">
                {spec && (
                  <dl className="space-y-3 border-t pt-5 text-sm">
                    <div className="flex justify-between gap-4"><dt className="text-muted-foreground">Paper size</dt><dd className="text-right font-semibold">{paperSizeLabel(spec.media_size ?? "ps_a4")}</dd></div>
                    <div className="flex justify-between gap-4"><dt className="text-muted-foreground">Paper type</dt><dd className="text-right font-semibold">{paperTypeLabel(spec.media_type ?? "pt_plainpaper")}</dd></div>
                    <div className="flex justify-between gap-4"><dt className="text-muted-foreground">Color</dt><dd className="text-right font-semibold">{colorModeLabel(spec.color_mode ?? "mono")}</dd></div>
                    <div className="flex justify-between gap-4"><dt className="text-muted-foreground">Quality</dt><dd className="text-right font-semibold">{qualityLabel(spec.print_quality ?? "normal")}</dd></div>
                    <div className="flex justify-between gap-4"><dt className="text-muted-foreground">Sides</dt><dd className="text-right font-semibold">{sidesLabel(spec.sides ?? "none")}</dd></div>
                  </dl>
                )}
                <Button asChild size="lg" variant="gold" className="w-full">
                  <Link to={`/order?mode=catalogue&product=${product.id}`}>Order this service <ArrowRight className="ml-2 h-4 w-4" aria-hidden="true" /></Link>
                </Button>
                <p className="text-center text-xs text-muted-foreground">Upload one source file. Our shop prepares and checks the final layout.</p>
              </CardContent>
            </Card>
          </div>
        )}
      </AsyncBoundary>
    </div>
  );
}
