import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ExternalLink, Pencil, Plus, Trash2 } from "lucide-react";
import { Link } from "react-router-dom";
import { toast } from "sonner";

import { AsyncBoundary } from "@/components/AsyncBoundary";
import { b1t1BenefitLabel } from "@/components/PromotionBenefitBadge";
import PromotionForm from "@/components/PromotionForm";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { PageHeader } from "@/components/PageHeader";
import { apiErrorMessage } from "@/lib/api";
import { fetchAllAdminCatalogueProducts } from "@/lib/catalogue";
import {
  deletePromotion,
  fetchAdminPromotions,
  fetchPromotionRedemptions,
  updatePromotion,
} from "@/lib/promotions";
import type { AdminPromotion } from "@/lib/types";
import { formatDateTime, formatPeso } from "@/lib/utils";

function benefitLabel(promotion: AdminPromotion): string {
  if (promotion.benefit_type === "percentage") return `${promotion.value}% off`;
  if (promotion.benefit_type === "fixed_amount") return `${formatPeso(promotion.value / 100)} off`;
  if (promotion.benefit_type === "buy1take1") return b1t1BenefitLabel(promotion.b1t1_quantity_threshold);
  return `${promotion.free_quantity} free product${promotion.free_quantity === 1 ? "" : "s"}`;
}

export default function AdminPromotionsPage() {
  const queryClient = useQueryClient();
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<AdminPromotion | null>(null);
  const [redemptionPromotion, setRedemptionPromotion] = useState("all");
  const [redemptionStatus, setRedemptionStatus] = useState("all");

  const promotionsQuery = useQuery({ queryKey: ["admin-promotions"], queryFn: fetchAdminPromotions });
  const productsQuery = useQuery({ queryKey: ["admin-catalogue-products", "all"], queryFn: () => fetchAllAdminCatalogueProducts() });
  const redemptionsQuery = useQuery({
    queryKey: ["promotion-redemptions", redemptionPromotion, redemptionStatus],
    queryFn: () => fetchPromotionRedemptions(
      redemptionPromotion === "all" ? undefined : Number(redemptionPromotion),
    ),
  });
  const promotions = promotionsQuery.data ?? [];
  const visibleRedemptions = (redemptionsQuery.data ?? []).filter((row) => redemptionStatus === "all" || row.status === redemptionStatus);

  const statusMutation = useMutation({
    mutationFn: ({ promotion, status }: { promotion: AdminPromotion; status: "active" | "paused" | "ended" | "draft" }) => updatePromotion(promotion.id, { status }),
    onSuccess: (saved) => {
      toast.success(`${saved.name} is now ${saved.status}.`);
      queryClient.invalidateQueries({ queryKey: ["admin-promotions"] });
    },
    onError: (error) => toast.error(apiErrorMessage(error)),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => deletePromotion(id),
    onSuccess: () => {
      toast.success("Promotion deleted.");
      queryClient.invalidateQueries({ queryKey: ["admin-promotions"] });
    },
    onError: (error) => toast.error(apiErrorMessage(error)),
  });

  function openCreate() {
    setEditing(null);
    setFormOpen(true);
  }

  function openEdit(promotion: AdminPromotion) {
    setEditing(promotion);
    setFormOpen(true);
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Promotions"
        description="Create limited-time offers, control redemption limits and budgets, and share crawler-friendly Facebook landing pages."
        actions={<Button onClick={openCreate}><Plus className="mr-2 h-4 w-4" aria-hidden="true" /> New promotion</Button>}
      />

      <AsyncBoundary
        isLoading={promotionsQuery.isLoading}
        error={promotionsQuery.error}
        isEmpty={promotions.length === 0}
        onRetry={() => promotionsQuery.refetch()}
        skeleton={<Skeleton className="h-64" />}
        empty={<p className="text-sm text-muted-foreground">No promotions yet. Create your first campaign to get started.</p>}
      >
        <div className="grid gap-4 lg:grid-cols-2">
          {promotions.map((promotion) => (
            <Card key={promotion.id}>
              <CardHeader>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <CardTitle className="text-base">{promotion.name}</CardTitle>
                    <CardDescription className="mt-1">{benefitLabel(promotion)}{promotion.eligible_category ? ` · ${promotion.eligible_category}` : ""}</CardDescription>
                  </div>
                  <Badge variant={promotion.is_live ? "default" : "secondary"}>{promotion.is_live ? "Live" : promotion.status}</Badge>
                </div>
              </CardHeader>
              <CardContent className="space-y-4">
                <dl className="grid grid-cols-2 gap-3 text-sm">
                  <div><dt className="text-xs text-muted-foreground">Redemptions</dt><dd className="font-medium">{promotion.redemption_count}{promotion.total_redemption_limit ? ` / ${promotion.total_redemption_limit}` : ""}</dd></div>
                  <div><dt className="text-xs text-muted-foreground">Remaining budget</dt><dd className="font-medium">{promotion.remaining_budget === null ? "No cap" : formatPeso(promotion.remaining_budget / 100)}</dd></div>
                  <div><dt className="text-xs text-muted-foreground">Starts</dt><dd className="font-medium">{formatDateTime(promotion.starts_at)}</dd></div>
                  <div><dt className="text-xs text-muted-foreground">Ends</dt><dd className="font-medium">{formatDateTime(promotion.ends_at)}</dd></div>
                </dl>
                <div className="flex flex-wrap gap-2 border-t pt-4">
                  <Button size="sm" variant="outline" onClick={() => openEdit(promotion)}><Pencil className="mr-1 h-4 w-4" aria-hidden="true" /> Edit</Button>
                  <Button size="sm" variant="ghost" asChild><Link to={`/offers/${promotion.slug}`}>View landing <ExternalLink className="ml-1 h-3.5 w-3.5" aria-hidden="true" /></Link></Button>
                  {promotion.status !== "ended" && <Button size="sm" variant="outline" onClick={() => statusMutation.mutate({ promotion, status: promotion.status === "active" ? "paused" : "active" })}>{promotion.status === "active" ? "Pause" : "Activate"}</Button>}
                  <Button size="sm" variant="ghost" className="ml-auto text-destructive" onClick={() => { if (window.confirm(`Delete “${promotion.name}”? Offers with order history cannot be deleted.`)) deleteMutation.mutate(promotion.id); }} aria-label={`Delete ${promotion.name}`}><Trash2 className="h-4 w-4" aria-hidden="true" /></Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      </AsyncBoundary>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Redemption history</CardTitle>
          <CardDescription>Reservations hold campaign capacity while files are processed; cancelled or rejected orders release it. A Buy 1 Take 1 row also shows the pieces it used from that customer's limit.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <Select value={redemptionPromotion} onValueChange={setRedemptionPromotion}><SelectTrigger aria-label="Filter redemptions by promotion"><SelectValue placeholder="All promotions" /></SelectTrigger><SelectContent><SelectItem value="all">All promotions</SelectItem>{promotions.map((promotion) => <SelectItem key={promotion.id} value={String(promotion.id)}>{promotion.name}</SelectItem>)}</SelectContent></Select>
            <Select value={redemptionStatus} onValueChange={setRedemptionStatus}><SelectTrigger aria-label="Filter redemptions by status"><SelectValue placeholder="All statuses" /></SelectTrigger><SelectContent><SelectItem value="all">All statuses</SelectItem><SelectItem value="reserved">Reserved</SelectItem><SelectItem value="redeemed">Redeemed</SelectItem><SelectItem value="released">Released</SelectItem></SelectContent></Select>
          </div>
          <AsyncBoundary isLoading={redemptionsQuery.isLoading} error={redemptionsQuery.error} isEmpty={visibleRedemptions.length === 0} onRetry={() => redemptionsQuery.refetch()} empty={<p className="text-sm text-muted-foreground">No redemptions match these filters.</p>}>
            <div className="overflow-x-auto"><Table><TableHeader><TableRow><TableHead>Order</TableHead><TableHead>Customer</TableHead><TableHead>Status</TableHead><TableHead>Discount</TableHead><TableHead>Free pieces</TableHead><TableHead>Reserved</TableHead></TableRow></TableHeader><TableBody>{visibleRedemptions.map((row) => <TableRow key={row.id}><TableCell><Link className="font-medium text-primary hover:underline" to={`/admin/orders/${row.order}`}>{row.order_tracking_id}</Link></TableCell><TableCell>{row.customer_email || "—"}</TableCell><TableCell><Badge variant="outline">{row.status}</Badge></TableCell><TableCell>{formatPeso(row.discount_amount / 100)}</TableCell><TableCell>{row.free_units || "—"}</TableCell><TableCell>{formatDateTime(row.reserved_at)}</TableCell></TableRow>)}</TableBody></Table></div>
          </AsyncBoundary>
        </CardContent>
      </Card>

      <PromotionForm open={formOpen} promotion={editing} products={productsQuery.data ?? []} onClose={() => setFormOpen(false)} onSaved={() => queryClient.invalidateQueries({ queryKey: ["admin-promotions"] })} />
    </div>
  );
}
