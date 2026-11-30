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
            <Card className="overflow-hidden">
              {product.cover_image_url ? (
                <img src={product.cover_image_url} alt={`${product.name} cover photo`} className="aspect-[4/3] w-full object-cover" />
              ) : (
                <div className="flex aspect-[4/3] items-center justify-center bg-muted text-primary/40" aria-hidden="true"><CheckCircle2 className="h-16 w-16" /></div>
              )}
              <CardContent className="space-y-4 p-6">
                <div>
                  <p className="text-xs font-medium uppercase tracking-wide text-primary">{product.category}</p>
                  <h1 className="mt-2 text-3xl font-bold tracking-tight">{product.name}</h1>
                </div>
                {product.description && <p className="leading-relaxed text-muted-foreground">{product.description}</p>}
                {product.instructions && (
                  <div className="rounded-lg border bg-muted/40 p-4">
                    <h2 className="text-sm font-semibold">Before you order</h2>
                    <p className="mt-1 whitespace-pre-line text-sm text-muted-foreground">{product.instructions}</p>
                  </div>
                )}
              </CardContent>
            </Card>
            <Card className="h-fit lg:sticky lg:top-20">
              <CardContent className="space-y-6 p-6">
                <div>
                  <p className="text-sm text-muted-foreground">Fixed price</p>
                  <p className="mt-1 text-4xl font-bold">{formatPeso(product.price_peso)}<span className="ml-2 text-base font-normal text-muted-foreground">per {product.unit_label}</span></p>
                  <p className="mt-2 text-sm text-muted-foreground">
                    Quantity: {product.min_quantity}{product.max_quantity ? `–${product.max_quantity}` : "+"} {product.unit_label}{product.max_quantity ? "s" : ""}
                  </p>
                </div>
                {spec && (
                  <dl className="space-y-3 border-t pt-5 text-sm">
                    <div className="flex justify-between gap-4"><dt className="text-muted-foreground">Paper size</dt><dd className="text-right font-medium">{paperSizeLabel(spec.media_size ?? "ps_a4")}</dd></div>
                    <div className="flex justify-between gap-4"><dt className="text-muted-foreground">Paper type</dt><dd className="text-right font-medium">{paperTypeLabel(spec.media_type ?? "pt_plainpaper")}</dd></div>
                    <div className="flex justify-between gap-4"><dt className="text-muted-foreground">Color</dt><dd className="text-right font-medium">{colorModeLabel(spec.color_mode ?? "mono")}</dd></div>
                    <div className="flex justify-between gap-4"><dt className="text-muted-foreground">Quality</dt><dd className="text-right font-medium">{qualityLabel(spec.print_quality ?? "normal")}</dd></div>
                    <div className="flex justify-between gap-4"><dt className="text-muted-foreground">Sides</dt><dd className="text-right font-medium">{sidesLabel(spec.sides ?? "none")}</dd></div>
                  </dl>
                )}
                <Button asChild size="lg" className="w-full">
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
