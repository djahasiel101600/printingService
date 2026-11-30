import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Search, Store } from "lucide-react";
import { Link } from "react-router-dom";

import { AsyncBoundary } from "@/components/AsyncBoundary";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/PageHeader";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchAllCatalogueProducts } from "@/lib/catalogue";
import { cn, formatPeso } from "@/lib/utils";

export default function CataloguePage() {
  const [search, setSearch] = useState("");
  const query = useQuery({ queryKey: ["catalogue-products", "all"], queryFn: () => fetchAllCatalogueProducts() });
  const products = useMemo(() => {
    const term = search.trim().toLowerCase();
    return (query.data ?? []).filter((product) =>
      !term || `${product.name} ${product.description} ${product.category}`.toLowerCase().includes(term),
    );
  }, [query.data, search]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Printing catalogue"
        description="Fixed-price services prepared by our shop. Choose a product, upload one source file, and select your quantity."
      />
      <div className="relative max-w-md">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
        <Input
          aria-label="Search catalogue"
          placeholder="Search products or categories"
          className="pl-9"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
      </div>
      <AsyncBoundary
        isLoading={query.isLoading}
        error={query.error}
        isEmpty={products.length === 0}
        onRetry={() => query.refetch()}
        skeleton={<div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">{[0, 1, 2].map((item) => <Skeleton key={item} className="h-72" />)}</div>}
        empty={<p className="text-sm text-muted-foreground">No catalogue services match your search.</p>}
      >
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {products.map((product) => (
            <Card key={product.id} className={cn("group overflow-hidden transition-shadow hover:shadow-lg", product.is_featured && "border-primary/50 ring-1 ring-primary/20")}>
              {product.cover_image_url ? (
                <img src={product.cover_image_url} alt={`${product.name} cover photo`} loading="lazy" decoding="async" className="aspect-[16/9] w-full object-cover" />
              ) : (
                <div className="flex aspect-[16/9] items-center justify-center bg-muted text-primary/50" aria-hidden="true"><Store className="h-10 w-10" /></div>
              )}
              <CardContent className="space-y-4 p-5">
                <div>
                  <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{product.category}</p>
                  <h2 className="mt-1 text-lg font-semibold"><Link to={`/catalogue/${product.slug}`} className="hover:underline">{product.name}</Link></h2>
                  {product.description && <p className="mt-2 line-clamp-3 text-sm text-muted-foreground">{product.description}</p>}
                </div>
                <div className="flex items-end justify-between gap-3 border-t pt-4">
                  <p className="text-xl font-bold">{formatPeso(product.price_peso)}<span className="ml-1 text-xs font-normal text-muted-foreground">per {product.unit_label}</span></p>
                  <Button asChild size="sm" variant="outline">
                    <Link to={`/catalogue/${product.slug}`}>Details <ArrowRight className="ml-1 h-4 w-4" aria-hidden="true" /></Link>
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      </AsyncBoundary>
    </div>
  );
}
