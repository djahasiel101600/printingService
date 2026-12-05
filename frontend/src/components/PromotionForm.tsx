import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";

import { Alert, AlertDescription } from "@/components/ui/alert";
import CriteriaEditor from "@/components/CriteriaEditor";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { apiErrorMessage } from "@/lib/api";
import { centavosToPesoInput, pesoToCentavos } from "@/lib/catalogue";
import {
  createPromotion,
  createPromotionCode,
  deletePromotionCode,
  updatePromotion,
  updatePromotionCode,
} from "@/lib/promotions";
import type { AdminPromotion, CatalogueProduct, PromotionBenefitType, ValidationCriterion } from "@/lib/types";
import { formatPeso } from "@/lib/utils";

interface PromotionFormProps {
  open: boolean;
  promotion: AdminPromotion | null;
  products: CatalogueProduct[];
  onClose: () => void;
  onSaved: () => void;
}

function localDateTime(value: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  const offset = date.getTimezoneOffset() * 60000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 16);
}

function isoOrNull(value: string): string | null {
  return value ? new Date(value).toISOString() : null;
}

export default function PromotionForm({ open, promotion, products, onClose, onSaved }: PromotionFormProps) {
  const queryClient = useQueryClient();
  const [form, setForm] = useState({
    name: "",
    description: "",
    benefit_type: "percentage" as PromotionBenefitType,
    value: "10",
    free_product: "",
    free_quantity: "1",
    b1t1_quantity_threshold: "1",
    eligible_product: "",
    eligible_category: "",
    min_spend: "",
    min_quantity: "1",
    starts_at: "",
    ends_at: "",
    status: "draft" as "draft" | "active" | "paused" | "ended",
    total_redemption_limit: "",
    per_customer_limit: "1",
    budget_amount: "",
    requires_code: false,
    requires_email_verified: true,
    is_featured: false,
    landing_title: "",
    landing_message: "",
    banner_text: "",
    terms_text: "",
    cta_label: "Claim this offer",
    validation_criteria: [] as ValidationCriterion[],
  });
  const [newCode, setNewCode] = useState("");
  const [codeLimit, setCodeLimit] = useState("");

  useEffect(() => {
    if (!open) return;
    setForm({
      name: promotion?.name ?? "",
      description: promotion?.description ?? "",
      benefit_type: promotion?.benefit_type ?? "percentage",
      value: promotion
        ? promotion.benefit_type === "percentage"
          ? String(promotion.value)
          : centavosToPesoInput(promotion.value)
        : "10",
      free_product: promotion?.free_product ? String(promotion.free_product) : "",
      free_quantity: String(promotion?.free_quantity ?? 1),
      b1t1_quantity_threshold: String(promotion?.b1t1_quantity_threshold ?? 1),
      eligible_product: promotion?.eligible_product ? String(promotion.eligible_product) : "",
      eligible_category: promotion?.eligible_category ?? "",
      min_spend: promotion?.min_spend ? centavosToPesoInput(promotion.min_spend) : "",
      min_quantity: String(promotion?.min_quantity ?? 1),
      starts_at: localDateTime(promotion?.starts_at ?? null),
      ends_at: localDateTime(promotion?.ends_at ?? null),
      status: promotion?.status ?? "draft",
      total_redemption_limit: promotion?.total_redemption_limit?.toString() ?? "",
      per_customer_limit: String(promotion?.per_customer_limit ?? 1),
      budget_amount: promotion?.budget_amount ? centavosToPesoInput(promotion.budget_amount) : "",
      requires_code: promotion?.requires_code ?? false,
      requires_email_verified: promotion?.requires_email_verified ?? true,
      is_featured: promotion?.is_featured ?? false,
      landing_title: promotion?.landing_title ?? "",
      landing_message: promotion?.landing_message ?? "",
      banner_text: promotion?.banner_text ?? "",
      terms_text: promotion?.terms_text ?? "",
      cta_label: promotion?.cta_label || "Claim this offer",
      validation_criteria: promotion?.validation_criteria ?? [],
    });
    setNewCode("");
    setCodeLimit("");
  }, [open, promotion]);

  function field<K extends keyof typeof form>(key: K, value: (typeof form)[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  const saveMutation = useMutation({
    mutationFn: async () => {
      const payload = {
        name: form.name.trim(),
        description: form.description.trim(),
        benefit_type: form.benefit_type,
        value: form.benefit_type === "percentage" ? Number(form.value) : pesoToCentavos(form.value),
        free_product:
          (form.benefit_type === "free_product" || form.benefit_type === "buy1take1") && form.free_product
            ? Number(form.free_product)
            : null,
        free_quantity: Number(form.free_quantity),
        b1t1_quantity_threshold: Number(form.b1t1_quantity_threshold) || 1,
        eligible_product: form.eligible_product ? Number(form.eligible_product) : null,
        eligible_category: form.eligible_category.trim(),
        min_spend: form.min_spend ? pesoToCentavos(form.min_spend) : 0,
        min_quantity: Number(form.min_quantity),
        starts_at: isoOrNull(form.starts_at),
        ends_at: isoOrNull(form.ends_at),
        status: form.status,
        total_redemption_limit: form.total_redemption_limit ? Number(form.total_redemption_limit) : null,
        per_customer_limit: Number(form.per_customer_limit),
        budget_amount: form.budget_amount ? pesoToCentavos(form.budget_amount) : null,
        requires_code: form.requires_code,
        requires_email_verified: form.requires_email_verified,
        is_featured: form.is_featured,
        landing_title: form.landing_title.trim(),
        landing_message: form.landing_message.trim(),
        banner_text: form.banner_text.trim(),
        terms_text: form.terms_text.trim(),
        cta_label: form.cta_label.trim() || "Claim this offer",
        validation_criteria: form.validation_criteria,
      };
      return promotion ? updatePromotion(promotion.id, payload) : createPromotion(payload);
    },
    onSuccess: () => {
      toast.success(promotion ? "Promotion updated." : "Promotion created.");
      queryClient.invalidateQueries({ queryKey: ["admin-promotions"] });
      onSaved();
      onClose();
    },
    onError: (error) => toast.error(apiErrorMessage(error)),
  });

  const addCodeMutation = useMutation({
    mutationFn: () => createPromotionCode(promotion!.id, {
      code: newCode,
      is_active: true,
      max_redemptions: codeLimit ? Number(codeLimit) : null,
    }),
    onSuccess: () => {
      setNewCode("");
      setCodeLimit("");
      queryClient.invalidateQueries({ queryKey: ["admin-promotions"] });
      onSaved();
      toast.success("Promotion code added.");
    },
    onError: (error) => toast.error(apiErrorMessage(error)),
  });

  const codeMutation = useMutation({
    mutationFn: ({ id, isActive }: { id: number; isActive: boolean }) => updatePromotionCode(id, { is_active: isActive }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-promotions"] });
      onSaved();
    },
    onError: (error) => toast.error(apiErrorMessage(error)),
  });

  const deleteCodeMutation = useMutation({
    mutationFn: (id: number) => deletePromotionCode(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-promotions"] });
      onSaved();
      toast.success("Promotion code deleted.");
    },
    onError: (error) => toast.error(apiErrorMessage(error)),
  });

  return (
    <Dialog open={open} onOpenChange={(value) => !value && onClose()}>
      <DialogContent className="max-h-[90vh] max-w-3xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{promotion ? "Edit promotion" : "Create promotion"}</DialogTitle>
          <DialogDescription>Configure the benefit, eligibility, limits, and Facebook landing-page content.</DialogDescription>
        </DialogHeader>
        <form onSubmit={(event) => { event.preventDefault(); saveMutation.mutate(); }} className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-2 sm:col-span-2"><Label htmlFor="promotion-name">Name</Label><Input id="promotion-name" value={form.name} onChange={(event) => field("name", event.target.value)} required /></div>
            <div className="space-y-2 sm:col-span-2"><Label htmlFor="promotion-description">Internal description</Label><Textarea id="promotion-description" value={form.description} onChange={(event) => field("description", event.target.value)} rows={2} /></div>
            <div className="space-y-2"><Label htmlFor="promotion-benefit">Benefit type</Label><Select value={form.benefit_type} onValueChange={(value) => field("benefit_type", value as typeof form.benefit_type)}><SelectTrigger id="promotion-benefit"><SelectValue /></SelectTrigger><SelectContent><SelectItem value="percentage">Percentage discount</SelectItem><SelectItem value="fixed_amount">Fixed discount</SelectItem><SelectItem value="free_product">Free catalogue product</SelectItem><SelectItem value="buy1take1">Buy 1 Take 1</SelectItem></SelectContent></Select></div>
            <div className="space-y-2"><Label htmlFor="promotion-value">{form.benefit_type === "percentage" ? "Percentage off" : form.benefit_type === "fixed_amount" ? "Discount amount (₱)" : "Fallback value (₱)"}</Label><Input id="promotion-value" type="number" min={form.benefit_type === "percentage" ? 1 : 0.01} max={form.benefit_type === "percentage" ? 100 : undefined} step={form.benefit_type === "percentage" ? 1 : 0.01} value={form.value} onChange={(event) => field("value", event.target.value)} required /></div>
            {(form.benefit_type === "free_product" || form.benefit_type === "buy1take1") && <><div className="space-y-2"><Label htmlFor="free-product">{form.benefit_type === "buy1take1" ? "Free item (optional)" : "Free product"}</Label><Select value={form.free_product || "none"} onValueChange={(value) => field("free_product", value === "none" ? "" : value)}><SelectTrigger id="free-product"><SelectValue /></SelectTrigger><SelectContent><SelectItem value="none">{form.benefit_type === "buy1take1" ? "The same product that was bought" : "Choose a product"}</SelectItem>{products.map((product) => <SelectItem key={product.id} value={String(product.id)}>{product.name}</SelectItem>)}</SelectContent></Select></div>{form.benefit_type === "free_product" ? <div className="space-y-2"><Label htmlFor="free-quantity">Free quantity</Label><Input id="free-quantity" type="number" min={1} value={form.free_quantity} onChange={(event) => field("free_quantity", event.target.value)} required /></div> : <div className="space-y-2"><Label htmlFor="b1t1-threshold">Buy / take quantity</Label><Input id="b1t1-threshold" type="number" min={1} value={form.b1t1_quantity_threshold} onChange={(event) => field("b1t1_quantity_threshold", event.target.value)} required /><p className="text-xs text-muted-foreground">Pieces a customer buys to earn the same number free — the free ones are printed on top of the ordered quantity.</p></div>}</>}
            <div className="space-y-2"><Label htmlFor="eligible-product">Eligible product</Label><Select value={form.eligible_product || "all"} onValueChange={(value) => field("eligible_product", value === "all" ? "" : value)}><SelectTrigger id="eligible-product"><SelectValue /></SelectTrigger><SelectContent><SelectItem value="all">Any catalogue product</SelectItem>{products.map((product) => <SelectItem key={product.id} value={String(product.id)}>{product.name}</SelectItem>)}</SelectContent></Select></div>
            <div className="space-y-2"><Label htmlFor="eligible-category">Or eligible category</Label><Input id="eligible-category" value={form.eligible_category} onChange={(event) => field("eligible_category", event.target.value)} placeholder="Optional exact category" /></div>
            <div className="space-y-2"><Label htmlFor="min-spend">Minimum spend (₱)</Label><Input id="min-spend" type="number" min={0} step="0.01" value={form.min_spend} onChange={(event) => field("min_spend", event.target.value)} /></div>
            <div className="space-y-2"><Label htmlFor="min-quantity">Minimum quantity</Label><Input id="min-quantity" type="number" min={1} value={form.min_quantity} onChange={(event) => field("min_quantity", event.target.value)} /></div>
            <div className="space-y-2"><Label htmlFor="starts-at">Starts at</Label><Input id="starts-at" type="datetime-local" value={form.starts_at} onChange={(event) => field("starts_at", event.target.value)} /></div>
            <div className="space-y-2"><Label htmlFor="ends-at">Ends at</Label><Input id="ends-at" type="datetime-local" value={form.ends_at} onChange={(event) => field("ends_at", event.target.value)} /></div>
            <div className="space-y-2"><Label htmlFor="promotion-status">Status</Label><Select value={form.status} onValueChange={(value) => field("status", value as typeof form.status)}><SelectTrigger id="promotion-status"><SelectValue /></SelectTrigger><SelectContent><SelectItem value="draft">Draft</SelectItem><SelectItem value="active">Active</SelectItem><SelectItem value="paused">Paused</SelectItem><SelectItem value="ended">Ended</SelectItem></SelectContent></Select></div>
            <div className="space-y-2"><Label htmlFor="total-limit">Total redemption limit</Label><Input id="total-limit" type="number" min={1} value={form.total_redemption_limit} onChange={(event) => field("total_redemption_limit", event.target.value)} placeholder="Unlimited" /></div>
            <div className="space-y-2"><Label htmlFor="customer-limit">Per-customer limit</Label><Input id="customer-limit" type="number" min={1} value={form.per_customer_limit} onChange={(event) => field("per_customer_limit", event.target.value)} /><p className="text-xs text-muted-foreground">Orders one customer may claim. For Buy 1 Take 1 it also caps the free pieces themselves, so a limit of 1 gives away one piece however many the customer buys.</p></div>
            <div className="space-y-2"><Label htmlFor="budget">Discount budget (₱)</Label><Input id="budget" type="number" min={0} step="0.01" value={form.budget_amount} onChange={(event) => field("budget_amount", event.target.value)} placeholder="No cap" /></div>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="flex items-center gap-2 text-sm"><Checkbox checked={form.requires_code} onCheckedChange={(value) => field("requires_code", value === true)} /> Requires a code</label>
            <label className="flex items-center gap-2 text-sm"><Checkbox checked={form.requires_email_verified} onCheckedChange={(value) => field("requires_email_verified", value === true)} /> Requires verified email</label>
            <label className="flex items-center gap-2 text-sm"><Checkbox checked={form.is_featured} onCheckedChange={(value) => field("is_featured", value === true)} /> Feature on homepage</label>
          </div>
          <div className="space-y-4 border-t pt-5">
            <h3 className="font-semibold">Facebook landing page</h3>
            <div className="space-y-2"><Label htmlFor="landing-title">Headline</Label><Input id="landing-title" value={form.landing_title} onChange={(event) => field("landing_title", event.target.value)} placeholder={form.name} /></div>
            <div className="space-y-2"><Label htmlFor="landing-message">Message</Label><Textarea id="landing-message" value={form.landing_message} onChange={(event) => field("landing_message", event.target.value)} rows={3} /></div>
            <div className="space-y-2"><Label htmlFor="banner-text">Homepage banner</Label><Input id="banner-text" value={form.banner_text} onChange={(event) => field("banner_text", event.target.value)} /></div>
            <div className="space-y-2"><Label htmlFor="terms-text">Offer terms</Label><Textarea id="terms-text" value={form.terms_text} onChange={(event) => field("terms_text", event.target.value)} rows={3} /></div>
            <div className="space-y-2"><Label htmlFor="cta-label">Button label</Label><Input id="cta-label" value={form.cta_label} onChange={(event) => field("cta_label", event.target.value)} /></div>
          </div>
          <div className="space-y-3 border-t pt-5">
            <CriteriaEditor
              rules={form.validation_criteria}
              onChange={(rules) => field("validation_criteria", rules)}
              disabled={saveMutation.isPending}
              idPrefix="promotion-criteria"
            />
          </div>
          {promotion && (
            <div className="space-y-3 border-t pt-5">
              <div><h3 className="font-semibold">Promotion codes</h3><p className="text-xs text-muted-foreground">Create at least one active code before activating a code-required offer.</p></div>
              <div className="flex flex-wrap gap-2"><Input aria-label="New promotion code" value={newCode} onChange={(event) => setNewCode(event.target.value.toUpperCase().replace(/\s/g, ""))} placeholder="NEWCODE" className="max-w-40" /><Input aria-label="Code redemption limit" type="number" min={1} value={codeLimit} onChange={(event) => setCodeLimit(event.target.value)} placeholder="Limit" className="max-w-28" /><Button type="button" variant="outline" onClick={() => addCodeMutation.mutate()} disabled={!newCode || addCodeMutation.isPending}><Plus className="mr-1 h-4 w-4" aria-hidden="true" /> Add code</Button></div>
              {promotion.codes.length === 0 ? <p className="text-sm text-muted-foreground">No codes yet.</p> : <ul className="divide-y rounded-md border">{promotion.codes.map((code) => <li key={code.id} className="flex items-center justify-between gap-3 p-3 text-sm"><div><p className="font-mono font-semibold">{code.code}</p><p className="text-xs text-muted-foreground">{code.redemption_count}{code.max_redemptions ? ` / ${code.max_redemptions}` : ""} redeemed</p></div><div className="flex gap-2"><Button type="button" size="sm" variant="outline" onClick={() => codeMutation.mutate({ id: code.id, isActive: !code.is_active })}>{code.is_active ? "Disable" : "Enable"}</Button><Button type="button" size="sm" variant="ghost" onClick={() => deleteCodeMutation.mutate(code.id)} aria-label={`Delete ${code.code}`}><Trash2 className="h-4 w-4" aria-hidden="true" /></Button></div></li>)}</ul>}
            </div>
          )}
          {promotion && promotion.budget_amount !== null && <Alert><AlertDescription>Budget used: {formatPeso(promotion.budget_used / 100)} of {formatPeso(promotion.budget_amount / 100)}</AlertDescription></Alert>}
          <DialogFooter><Button type="button" variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" disabled={saveMutation.isPending}>{saveMutation.isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" />}{promotion ? "Save changes" : "Create promotion"}</Button></DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
