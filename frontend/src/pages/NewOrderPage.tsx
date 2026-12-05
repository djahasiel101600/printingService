import { useEffect, useState } from "react";
import type { ChangeEvent, DragEvent, FormEvent, ReactNode } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import {
  Check,
  ChevronDown,
  Circle,
  Eye,
  FileImage,
  FileText,
  Gift,
  Loader2,
  RotateCcw,
  Search,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  Upload,
  UserCheck,
  X,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuth } from "@/components/auth";
import { api, apiErrorMessage, criteriaFailures, saveGuestOrder } from "@/lib/api";
import {
  checkCriteria,
  mergeCriteria,
  measureImageDimensions,
} from "@/lib/criteria";
import {
  colorModeLabel,
  formatBytes,
  paperSizeLabel,
  paperTypeLabel,
  qualityLabel,
  sidesLabel,
} from "@/lib/constants";
import QuoteBreakdown from "@/components/QuoteBreakdown";
import { b1t1DeliveryNote } from "@/components/PromotionBenefitBadge";
import CatalogueOrderFields from "@/components/CatalogueOrderFields";
import PromotionOrderFields from "@/components/PromotionOrderFields";
import { fetchAllCatalogueProducts } from "@/lib/catalogue";
import { captureAttribution, getOrderAttribution } from "@/lib/attribution";
import { quoteFilesFromEstimate } from "@/lib/quotes";
import type {
  Capabilities,
  CustomerOption,
  EstimateFile,
  EstimateResponse,
  Order,
  PrintSpecification,
  Quote,
} from "@/lib/types";
import SpecFields, {
  ADVANCED_SPEC_KEYS,
  DEFAULT_SPEC,
} from "@/components/SpecFields";
import { cn, formatPeso, formatQuantityUnit } from "@/lib/utils";

export type GuestMethod = "email" | "phone" | "facebook";

/** Mirrors PREVIEWABLE_EXTENSIONS in backend/apps/orders/models.py. */
const ACCEPTED_TYPES =
  ".pdf,.jpg,.jpeg,.png,.webp,.docx,.xlsx,.pptx,.txt,.md,.csv";
/** Same list without the dots, so dropped files can be checked the way the picker checks them. */
const ACCEPTED_EXTENSIONS = ACCEPTED_TYPES.split(",").map((t) => t.slice(1));
/** Extensions the printer accepts directly, so only these get a local preview. */
const PRINTABLE_TYPES = ["pdf", "jpg", "jpeg", "png", "webp"];
const IMAGE_TYPES = ["jpg", "jpeg", "png", "webp"];

const CONTACT_METHODS: { value: GuestMethod; label: string; id: string }[] = [
  { value: "email", label: "Email", id: "gm-email" },
  { value: "phone", label: "Phone", id: "gm-phone" },
  { value: "facebook", label: "Facebook", id: "gm-fb" },
];

const CONTACT_FIELD: Record<
  GuestMethod,
  { label: string; placeholder: string }
> = {
  email: { label: "Email address", placeholder: "name@example.com" },
  phone: { label: "Phone number", placeholder: "Mobile number" },
  facebook: {
    label: "Facebook name",
    placeholder: "Name on your Facebook profile",
  },
};

const extensionOf = (name: string) =>
  name.split(".").pop()?.toLowerCase() ?? "";
/** Two picks of the same file are the same file, whatever the order they arrive in. */
const fileKey = (f: File) => `${f.name}:${f.size}:${f.lastModified}`;
const customerName = (c: CustomerOption) =>
  c.first_name || c.last_name
    ? `${c.first_name} ${c.last_name}`.trim()
    : c.email;
const plural = (n: number, one: string, many: string) => (n === 1 ? one : many);

/** Waits for typing to pause so the customer search doesn't fire on every keystroke. */
function useDebounced<T>(value: T, delay = 250) {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}

/** Numbered card titles, since the page really is a sequence of steps. */
function StepTitle({ step, children }: { step?: number; children: ReactNode }) {
  return (
    <CardTitle className="flex items-center gap-2.5">
      {step !== undefined && (
        <span
          aria-hidden="true"
          className="brand-gradient flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold text-primary-foreground shadow-brand"
        >
          {step}
        </span>
      )}
      {children}
    </CardTitle>
  );
}

interface FormErrors {
  files?: string;
  product?: string;
  quantity?: string;
  quote?: string;
  /** Product/promotion validation criteria the current upload violates. */
  criteria?: string;
  name?: string;
  value?: string;
}

interface GuestDetailsProps {
  name: string;
  method: GuestMethod;
  value: string;
  onName: (v: string) => void;
  onMethod: (v: GuestMethod) => void;
  onValue: (v: string) => void;
  title?: string;
  description?: string;
  /** Optional, so existing callers (the /q wizard) keep working unchanged. */
  step?: number;
  errors?: { name?: string; value?: string };
}

/** Shared "who is this order for" card — guests filling their own details and
 * admins entering a walk-in customer's details use the same UI.
 * Exported for the /q quick-print wizard. */
export function GuestDetailsCard({
  name,
  method,
  value,
  onName,
  onMethod,
  onValue,
  title = "Your details",
  description = "So we can send you updates about your order.",
  step,
  errors,
}: GuestDetailsProps) {
  const field = CONTACT_FIELD[method];
  return (
    <Card>
      <CardHeader>
        <StepTitle step={step}>{title}</StepTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="space-y-1.5">
          <Label htmlFor="guest-name">Name</Label>
          <Input
            id="guest-name"
            value={name}
            onChange={(e) => onName(e.target.value)}
            autoComplete="name"
            required
            aria-invalid={!!errors?.name}
            aria-describedby={errors?.name ? "guest-name-error" : undefined}
            className={cn(
              errors?.name &&
                "border-destructive focus-visible:ring-destructive",
            )}
          />
          {errors?.name && (
            <p id="guest-name-error" className="text-sm text-destructive">
              {errors.name}
            </p>
          )}
        </div>
        <div className="space-y-1.5">
          <Label id="guest-method-label">How should we contact you?</Label>
          <RadioGroup
            value={method}
            onValueChange={(v) => onMethod(v as GuestMethod)}
            aria-labelledby="guest-method-label"
            className="flex flex-wrap gap-2"
          >
            {CONTACT_METHODS.map((m) => (
              // The whole box is the label, so the tap target is the box, not the 16px radio.
              <Label
                key={m.value}
                htmlFor={m.id}
                className={cn(
                  "flex min-w-[7rem] flex-1 cursor-pointer items-center gap-2 rounded-pill border p-2.5 font-normal transition-colors",
                  method === m.value
                    ? "border-primary bg-primary/10 font-semibold text-primary shadow-sm"
                    : "hover:bg-accent/50",
                )}
              >
                <RadioGroupItem value={m.value} id={m.id} />
                {m.label}
              </Label>
            ))}
          </RadioGroup>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="guest-value">{field.label}</Label>
          <Input
            id="guest-value"
            type={
              method === "email" ? "email" : method === "phone" ? "tel" : "text"
            }
            autoComplete={
              method === "email" ? "email" : method === "phone" ? "tel" : "off"
            }
            placeholder={field.placeholder}
            value={value}
            onChange={(e) => onValue(e.target.value)}
            required
            aria-invalid={!!errors?.value}
            aria-describedby={errors?.value ? "guest-value-error" : undefined}
            className={cn(
              errors?.value &&
                "border-destructive focus-visible:ring-destructive",
            )}
          />
          {errors?.value && (
            <p id="guest-value-error" className="text-sm text-destructive">
              {errors.value}
            </p>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

export default function NewOrderPage({
  adminMode = false,
}: {
  adminMode?: boolean;
}) {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const isCatalogue = searchParams.get("mode") === "catalogue";
  const requestedCatalogueProductId = searchParams.get("product") ?? "";
  const [promotionInput, setPromotionInput] = useState(searchParams.get("promotion") ?? "");
  const [promotionCodeInput, setPromotionCodeInput] = useState(searchParams.get("code") ?? "");
  const promotion = useDebounced(promotionInput.trim(), 350);
  const promotionCode = useDebounced(promotionCodeInput.trim(), 350);
  const searchString = searchParams.toString();
  useEffect(() => {
    captureAttribution(new URLSearchParams(searchString));
  }, [searchString]);
  const [files, setFiles] = useState<File[]>([]);
  /** Orientation only affects picture files, so the control follows the uploads. */
  const hasImages = files.some((file) =>
    /\.(jpe?g|png|webp)$/i.test(file.name),
  );
  const [localPreview, setLocalPreview] = useState<{
    file: File;
    url: string;
  } | null>(null);
  const [spec, setSpec] = useState<PrintSpecification>(DEFAULT_SPEC);
  /** Print settings are tucked away for customers (we pick sensible ones); staff see them open. */
  const [showSettings, setShowSettings] = useState(adminMode);
  const [guestName, setGuestName] = useState("");
  const [guestMethod, setGuestMethod] = useState<GuestMethod>("email");
  const [guestValue, setGuestValue] = useState("");
  // Admin "order on behalf of a customer" helpers
  const [customerSearch, setCustomerSearch] = useState("");
  const debouncedSearch = useDebounced(customerSearch);
  const [selectedCustomer, setSelectedCustomer] =
    useState<CustomerOption | null>(null);
  const [dragging, setDragging] = useState(false);
  const [errors, setErrors] = useState<FormErrors>({});
  const [uploadPct, setUploadPct] = useState<number | null>(null);
  const [catalogueProductId, setCatalogueProductId] = useState(
    requestedCatalogueProductId,
  );
  const [catalogueQuantity, setCatalogueQuantity] = useState("1");
  const [catalogueInstructions, setCatalogueInstructions] = useState("");

  const capabilitiesQuery = useQuery({
    queryKey: ["capabilities"],
    queryFn: async () => {
      const { data } = await api.get<Capabilities>("/printing/capabilities/");
      return data;
    },
    enabled: !isCatalogue,
  });

  const catalogueProductsQuery = useQuery({
    queryKey: ["catalogue-products"],
    queryFn: () => fetchAllCatalogueProducts(),
    enabled: isCatalogue,
  });
  const catalogueProducts = catalogueProductsQuery.data ?? [];
  const selectedProduct = catalogueProducts.find(
    (product) => String(product.id) === catalogueProductId,
  );

  useEffect(() => {
    if (selectedProduct) {
      setCatalogueQuantity(String(selectedProduct.min_quantity));
    }
  }, [selectedProduct?.id]);

  const catalogueQuantityIsValid = Boolean(
    selectedProduct &&
      /^\d+$/.test(catalogueQuantity) &&
      Number.isSafeInteger(Number(catalogueQuantity)) &&
      Number(catalogueQuantity) >= selectedProduct.min_quantity &&
      (selectedProduct.max_quantity === null ||
        Number(catalogueQuantity) <= selectedProduct.max_quantity),
  );
  const catalogueQuantityNumber = catalogueQuantityIsValid
    ? Number(catalogueQuantity)
    : null;

  const customersQuery = useQuery({
    queryKey: ["admin-customers", debouncedSearch],
    queryFn: async () => {
      const { data } = await api.get<CustomerOption[]>("/admin/customers/", {
        params: { search: debouncedSearch.trim() },
      });
      return data;
    },
    enabled:
      adminMode && debouncedSearch.trim().length >= 1 && !selectedCustomer,
  });

  // -------------------------------------------------- live quote (pre-order)
  // Page-count estimate: call the estimate endpoint whenever files change so
  // the quote uses real page counts instead of guesses (PRD FR-16).
  const [estimate, setEstimate] = useState<EstimateResponse | null>(null);

  const estimateMutation = useMutation({
    mutationFn: async () => {
      const formData = new FormData();
      files.forEach((f) => formData.append("files", f));
      const { data } = await api.post<EstimateResponse>("/orders/estimate/", formData);
      return data;
    },
    onSuccess: (data) => setEstimate(data),
    onError: () => setEstimate(null),
  });

  // Custom orders use real page counts. Catalogue prices never depend on them.
  useEffect(() => {
    if (isCatalogue || files.length === 0) {
      setEstimate(null);
      return;
    }
    estimateMutation.mutate();
  }, [files, isCatalogue]);

  // Debounced quote input: spec + real page counts from the estimate.
  interface QuoteInput {
    spec: PrintSpecification;
    files: EstimateFile[];
  }
  const [quoteInput, setQuoteInput] = useState<QuoteInput | null>(null);
  useEffect(() => {
    if (isCatalogue || !estimate) {
      setQuoteInput(null);
      return;
    }
    const next: QuoteInput = {
      spec,
      files: estimate.files,
    };
    const timer = setTimeout(() => setQuoteInput(next), 350);
    return () => clearTimeout(timer);
  }, [estimate, spec, isCatalogue]);

  const quoteQuery = useQuery({
    queryKey: ["new-order-quote", quoteInput, promotion, promotionCode],
    enabled: !isCatalogue && quoteInput !== null && files.length > 0,
    queryFn: async () => {
      if (!quoteInput) return null;
      const specs = quoteFilesFromEstimate(quoteInput.spec, quoteInput.files);
      const { data } = await api.post<Quote>("/orders/quote/", {
        files: specs,
        ...(promotion ? { promotion } : {}),
        ...(promotionCode ? { promotion_code: promotionCode } : {}),
      });
      return data;
    },
    retry: false,
  });
  const catalogueQuoteQuery = useQuery({
    queryKey: ["catalogue-quote", catalogueProductId, catalogueQuantity, promotion, promotionCode],
    enabled:
      isCatalogue &&
      selectedProduct !== undefined &&
      catalogueQuantityNumber !== null,
    queryFn: async () => {
      const { data } = await api.post<Quote>("/orders/quote/", {
        order_mode: "catalogue",
        product_id: Number(catalogueProductId),
        product_quantity: catalogueQuantityNumber,
        ...(promotion ? { promotion } : {}),
        ...(promotionCode ? { promotion_code: promotionCode } : {}),
      });
      return data;
    },
    retry: false,
  });
  const quote = isCatalogue ? catalogueQuoteQuery.data : quoteQuery.data;

  function selectOrderMode(mode: "custom" | "catalogue") {
    const next = new URLSearchParams(searchParams);
    if (mode === "catalogue") next.set("mode", "catalogue");
    else next.delete("mode");
    setSearchParams(next);
    setErrors((prev) => ({
      ...prev,
      files: undefined,
      product: undefined,
      quantity: undefined,
      quote: undefined,
      criteria: undefined,
    }));
    if (mode === "catalogue" && files.length > 1) {
      setErrors((prev) => ({
        ...prev,
        files: "Catalogue orders require exactly one source file. Remove the extra files.",
      }));
    }
  }

  function changeCatalogueProduct(id: string) {
    setCatalogueProductId(id);
    const product = catalogueProducts.find((item) => String(item.id) === id);
    if (product) setCatalogueQuantity(String(product.min_quantity));
    setErrors((prev) => ({ ...prev, product: undefined, quantity: undefined, quote: undefined, criteria: undefined }));
  }

  const submitMutation = useMutation({
    mutationFn: async () => {
      const formData = new FormData();
      files.forEach((f) => formData.append("files", f));
      if (isCatalogue) {
        formData.append("order_mode", "catalogue");
        formData.append("product_id", catalogueProductId);
        formData.append("product_quantity", String(catalogueQuantityNumber));
        // Send only customer notes: product defaults must win over custom defaults.
        formData.append(
          "spec",
          JSON.stringify({ free_text_instructions: catalogueInstructions.trim() }),
        );
      } else {
        formData.append("spec", JSON.stringify(spec));
      }
      if (promotion) formData.append("promotion", promotion);
      if (promotionCode) formData.append("promotion_code", promotionCode);
      for (const [key, value] of Object.entries(getOrderAttribution())) {
        if (value) formData.append(key, value);
      }
      if (adminMode) {
        if (selectedCustomer) {
          formData.append("customer_user_id", String(selectedCustomer.id));
        } else {
          formData.append("guest_name", guestName);
          formData.append("guest_contact_method", guestMethod);
          formData.append("guest_contact_value", guestValue);
        }
      } else if (!user) {
        formData.append("guest_name", guestName);
        formData.append("guest_contact_method", guestMethod);
        formData.append("guest_contact_value", guestValue);
      }
      // The API answers { order, quote } — never treat the envelope as the order.
      const { data } = await api.post<{ order: Order; quote: Quote }>(
        "/orders/",
        formData,
        {
          // Large PDFs can take a while; show that something is happening.
          onUploadProgress: (e) =>
            setUploadPct(
              e.total ? Math.round((e.loaded / e.total) * 100) : null,
            ),
        },
      );
      return data.order;
    },
    onSuccess: (order) => {
      if (adminMode) {
        toast.success(
          `Order ${order.tracking_id} created for ${order.client_name}.`,
        );
        navigate(`/admin/orders/${order.id}`);
        return;
      }
      if (!user) {
        saveGuestOrder({
          id: order.id,
          tracking_id: order.tracking_id,
          created_at: order.created_at,
        });
      }
      toast.success(`Order ${order.tracking_id} created!`);
      navigate(`/orders/${order.id}`, {
        state: { justCreated: true, trackingId: order.tracking_id },
      });
    },
    onError: (err) => {
      // Structured criteria rejection: show each unmet rule and re-gate submit.
      const failures = criteriaFailures(err);
      if (failures && failures.length > 0) {
        const message = failures.map((failure) => failure.hint).join(" ");
        setErrors((prev) => ({ ...prev, criteria: message }));
        toast.error(message);
        return;
      }
      toast.error(apiErrorMessage(err));
    },
    onSettled: () => setUploadPct(null),
  });

  // Object URLs hold the whole file in memory until revoked. Revoke when the
  // preview changes, closes, or the page unmounts.
  useEffect(() => {
    return () => {
      if (localPreview) URL.revokeObjectURL(localPreview.url);
    };
  }, [localPreview]);

  // Losing a list of chosen files to a stray refresh is the worst moment on this page.
  useEffect(() => {
    if (files.length === 0 || submitMutation.isPending) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [files.length, submitMutation.isPending]);

  /** Shared by the file picker and drag-and-drop, so both enforce the same rules. */
  function addFiles(incoming: File[]) {
    if (incoming.length === 0) return;
    const known = new Set(files.map(fileKey));
    const accepted: File[] = [];
    const rejected: string[] = [];
    let duplicates = 0;
    for (const f of incoming) {
      if (!ACCEPTED_EXTENSIONS.includes(extensionOf(f.name))) {
        rejected.push(f.name);
      } else if (known.has(fileKey(f))) {
        duplicates += 1;
      } else {
        known.add(fileKey(f));
        accepted.push(f);
      }
    }
    if (accepted.length > 0) {
      // Start resolving image dimensions now so min_resolution rules can gate
      // submit (and re-render via validate) as soon as decoding finishes.
      accepted.forEach(measureImageDimensions);
      if (isCatalogue) {
        setFiles(accepted.slice(0, 1));
        if (accepted.length > 1 || files.length > 0) {
          toast.info(
            "Catalogue orders use one source file. The first selected file was kept.",
          );
        }
      } else {
        setFiles((prev) => [...prev, ...accepted]);
      }
      setErrors((prev) => ({ ...prev, files: undefined, criteria: undefined }));
    }
    if (rejected.length > 0) {
      toast.error(
        `${rejected.length === 1 ? rejected[0] : `${rejected.length} files`} can't be printed here yet. ` +
          "Try saving it as a PDF first. We accept PDF, JPG, PNG, WEBP, DOCX, XLSX, PPTX, TXT, MD and CSV.",
      );
    }
    if (duplicates > 0) {
      toast.info(
        duplicates === 1
          ? "That file is already in your list."
          : `${duplicates} files were already in your list.`,
      );
    }
  }

  function onFileChange(e: ChangeEvent<HTMLInputElement>) {
    addFiles(Array.from(e.target.files ?? []));
    // Clear the input so picking the same file again after removing it still fires.
    e.target.value = "";
  }

  function onDrop(e: DragEvent<HTMLLabelElement>) {
    e.preventDefault();
    setDragging(false);
    addFiles(Array.from(e.dataTransfer.files));
  }

  function removeFile(idx: number) {
    setFiles((prev) => prev.filter((_, i) => i !== idx));
  }

  const needsGuestDetails = adminMode ? !selectedCustomer : !user;

  function validate(): FormErrors {
    const next: FormErrors = {};
    if (isCatalogue) {
      if (files.length !== 1) {
        next.files =
          files.length === 0
            ? "Add one source photo or file for this service."
            : "Catalogue orders require exactly one source file. Remove the extra files.";
      }
      if (!selectedProduct) {
        next.product = "Choose a catalogue service.";
      } else if (!catalogueQuantityIsValid) {
        next.quantity =
          selectedProduct.max_quantity === null
            ? `Enter a whole number of at least ${selectedProduct.min_quantity}.`
            : `Enter a whole number from ${selectedProduct.min_quantity} to ${selectedProduct.max_quantity}.`;
      }
      if (!quote || catalogueQuoteQuery.isError) {
        next.quote = catalogueQuoteQuery.isError
          ? "We couldn't load the fixed price. Try again before placing the order."
          : "Wait for the fixed price to load before placing the order.";
      }
      // Pre-order requirements: prefer the server-merged quote rules; the
      // product's own list is the fallback while the quote is still loading.
      const criteriaRules =
        quote?.criteria?.rules ??
        (selectedProduct
          ? (() => {
              try {
                return mergeCriteria(selectedProduct.validation_criteria ?? []);
              } catch {
                return [];
              }
            })()
          : []);
      if (criteriaRules.length > 0 && files.length > 0) {
        const { failures } = checkCriteria(criteriaRules, files);
        if (failures.length > 0) {
          next.criteria = failures.map((failure) => failure.hint).join(" ");
        }
      }
    } else if (files.length === 0) {
      next.files = "Add at least one file to print.";
    }
    if (!adminMode && (promotion || promotionCode)) {
      const activeQuoteError = isCatalogue ? catalogueQuoteQuery.error : quoteQuery.error;
      if (!quote || activeQuoteError) {
        next.quote = activeQuoteError
          ? "Fix the promotion error before placing the order."
          : "Wait for the promotion price update before placing the order.";
      }
    }
    if (needsGuestDetails) {
      if (!guestName.trim()) {
        next.name = adminMode
          ? "Enter the customer's name."
          : "Enter your name.";
      }
      const value = guestValue.trim();
      if (!value) {
        next.value = `Enter ${adminMode ? "the customer's" : "your"} ${CONTACT_FIELD[guestMethod].label.toLowerCase()}.`;
      } else if (guestMethod === "email" && !/^\S+@\S+\.\S+$/.test(value)) {
        next.value = "Enter a valid email address.";
      }
    }
    return next;
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    const next = validate();
    setErrors(next);
    if (Object.keys(next).length > 0) {
      toast.error(
        adminMode && !selectedCustomer && (next.name || next.value)
          ? "Select a registered customer, or enter the customer's name and contact details."
          : next.criteria
            || "Please fix the highlighted fields.",
      );
      // Move focus to the first problem so keyboard and screen-reader users land on it.
      const firstId = next.files || next.criteria
        ? "file-upload"
        : next.product
          ? "catalogue-product"
          : next.quantity
            ? "catalogue-quantity"
            : next.quote
              ? "promotion-code"
              : next.name
                ? "guest-name"
                : next.value
                  ? "guest-value"
                  : "catalogue-product";
      document.getElementById(firstId)?.focus();
      return;
    }
    submitMutation.mutate();
  }

  const capabilities = capabilitiesQuery.data ?? null;
  const showGuestCard = needsGuestDetails;
  const totalBytes = files.reduce((sum, f) => sum + f.size, 0);
  const isSubmitting = submitMutation.isPending;

  // Step numbers follow what is actually on screen.
  const customerStep = 3;
  const guestStep = adminMode ? 4 : 3;

  // ---------------------------------------------------------- plain language
  /** Only the advanced fields: a changed color or paper type is a normal choice, not a "custom" state. */
  const advancedChanged = ADVANCED_SPEC_KEYS.some((k) => spec[k] !== DEFAULT_SPEC[k]);
  const advancedSummary = [
    paperSizeLabel(spec.media_size),
    sidesLabel(spec.sides),
    `${spec.copies} ${plural(Number(spec.copies), "copy", "copies")}`,
    qualityLabel(spec.print_quality),
  ].join(" · ");
  function resetAdvanced() {
    setSpec((prev) => {
      const next = { ...prev };
      for (const k of ADVANCED_SPEC_KEYS) {
        (next as Record<string, unknown>)[k] = DEFAULT_SPEC[k];
      }
      return next;
    });
  }

  // What's still missing, shown as a checklist so the person always knows what's left.
  const contactDone = !needsGuestDetails || (!!guestName.trim() && !!guestValue.trim());
  const checklist = [
    ...(isCatalogue
      ? [
          { label: "Choose a catalogue service", done: !!selectedProduct },
          { label: "Set a valid quantity", done: catalogueQuantityIsValid },
          { label: "Add one source file", done: files.length === 1 && !errors.criteria },
          { label: "Confirm the fixed price", done: !!quote && !catalogueQuoteQuery.isError },
        ]
      : [{ label: "Add your files", done: files.length > 0 }]),
    ...(needsGuestDetails
      ? [{ label: "Tell us how to reach you", done: contactDone }]
      : []),
    ...(!adminMode && (promotion || promotionCode)
      ? [{ label: "Apply the promotion", done: !!quote && !(isCatalogue ? catalogueQuoteQuery.isError : quoteQuery.isError) }]
      : []),
  ];
  const readyToOrder = checklist.every((c) => c.done);

  const forWhom = adminMode
    ? selectedCustomer
      ? customerName(selectedCustomer)
      : guestName.trim() || "Not set yet"
    : user
      ? user.first_name || user.email
      : guestName.trim() || "Not set yet";

  const promotionSettled = promotionInput.trim() === promotion && promotionCodeInput.trim() === promotionCode;
  const estimating = !isCatalogue && estimateMutation.isPending;
  const quotePending = !promotionSettled || (isCatalogue
    ? catalogueQuoteQuery.isFetching
    : estimating || quoteQuery.isFetching);
  const totalPages = isCatalogue ? 0 : (estimate?.total_pages ?? 0);
  // Buy 1 Take 1 prints more pieces than the customer typed; say so in plain words.
  const b1t1Note = quote ? b1t1DeliveryNote(quote, selectedProduct?.unit_label) : "";

  return (
    <>
      <form onSubmit={onSubmit} noValidate className="space-y-6">
        <div className="space-y-3">
          <h1 className="text-3xl font-extrabold tracking-tight">
            {adminMode ? "New order for a customer" : "What would you like to print?"}
          </h1>
          <p className="max-w-2xl text-muted-foreground">
            {adminMode
              ? isCatalogue
                ? "Create a fixed-price catalogue order for a customer. The shop prepares the final layout before printing."
                : "Create an order on behalf of a customer. It will appear in Admin → Orders like any other order."
              : isCatalogue
                ? "Choose a fixed-price service, upload one source file, and tell us how many finished pieces you need."
                : "Add your files and we'll take care of the rest. No printer settings to figure out, and a real person reviews every job before it prints."}
          </p>
          {!adminMode && (
            <ul className="flex flex-wrap gap-2 pt-1 text-sm">
              <li className="pill-soft">
                <Upload className="h-4 w-4" aria-hidden="true" />
                Any common file works
              </li>
              <li className="pill-soft">
                <Sparkles className="h-4 w-4" aria-hidden="true" />
                {isCatalogue ? "Fixed price before you order" : "Settings are chosen for you"}
              </li>
              <li className="pill-soft">
                <UserCheck className="h-4 w-4" aria-hidden="true" />
                Checked by a person before printing
              </li>
            </ul>
          )}
        </div>

        {/* Segmented control: one pill containing the two order modes, so the
            choice reads as a switch rather than two loose buttons. */}
        <div
          className="grid grid-cols-2 gap-1.5 rounded-pill border bg-muted/60 p-1.5"
          aria-label="Order type"
        >
          <Button
            type="button"
            variant={!isCatalogue ? "default" : "ghost"}
            aria-pressed={!isCatalogue}
            className="shadow-none"
            onClick={() => selectOrderMode("custom")}
          >
            Custom print
          </Button>
          <Button
            type="button"
            variant={isCatalogue ? "default" : "ghost"}
            aria-pressed={isCatalogue}
            className="shadow-none"
            onClick={() => selectOrderMode("catalogue")}
          >
            Catalogue service
          </Button>
        </div>

        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem] lg:items-start">
          <div className="space-y-6">
            {isCatalogue && (
              <CatalogueOrderFields
                products={catalogueProducts}
                isLoading={catalogueProductsQuery.isLoading}
                loadError={catalogueProductsQuery.error}
                onRetryProducts={() => catalogueProductsQuery.refetch()}
                productId={catalogueProductId}
                quantity={catalogueQuantity}
                instructions={catalogueInstructions}
                errors={{
                  product: errors.product,
                  quantity: errors.quantity,
                  quote: errors.quote,
                  criteria: errors.criteria,
                }}
                quote={catalogueQuoteQuery.data ?? null}
                quoteLoading={catalogueQuoteQuery.isFetching}
                quoteError={catalogueQuoteQuery.error}
                onRetryQuote={() => catalogueQuoteQuery.refetch()}
                onProductChange={changeCatalogueProduct}
                onQuantityChange={(value) => {
                  setCatalogueQuantity(value);
                  setErrors((prev) => ({ ...prev, quantity: undefined, quote: undefined }));
                }}
                onInstructionsChange={setCatalogueInstructions}
              />
            )}

            {!adminMode && (
              <PromotionOrderFields
                promotion={promotionInput}
                code={promotionCodeInput}
                quote={quote ?? null}
                quoteLoading={quotePending && (!!promotion || !!promotionCode)}
                quoteError={isCatalogue ? catalogueQuoteQuery.error : quoteQuery.error}
                onPromotionChange={setPromotionInput}
                onCodeChange={setPromotionCodeInput}
              />
            )}

            <Card>
              <CardHeader>
                <StepTitle step={isCatalogue ? 2 : 1}>
                  {isCatalogue ? "Upload your source file" : "Add your files"}
                </StepTitle>
                <CardDescription>
                  {isCatalogue
                    ? "Upload one photo or source file. The shop turns it into the finished layout for this service."
                    : "Word, Excel, PowerPoint, PDF, photos and text files all work. Anything that needs converting, we convert for you."}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <label
                  htmlFor="file-upload"
                  onDragOver={(e) => {
                    e.preventDefault();
                    setDragging(true);
                  }}
                  onDragLeave={(e) => {
                    // Moving over a child element fires dragleave on the label; ignore that.
                    if (!e.currentTarget.contains(e.relatedTarget as Node))
                      setDragging(false);
                  }}
                  onDrop={onDrop}
                  className={cn(
                    "flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed p-8 text-center transition-colors focus-within:ring-2 focus-within:ring-ring focus-within:ring-offset-2",
                    dragging
                      ? "border-primary bg-primary/10"
                      : errors.files
                        ? "border-destructive/60 bg-destructive/5"
                        : "border-primary/35 brand-wash hover:border-primary/60",
                  )}
                >
                  <span
                    aria-hidden="true"
                    className="brand-gradient mb-3 flex h-12 w-12 items-center justify-center rounded-full text-primary-foreground shadow-brand"
                  >
                    <Upload className="h-6 w-6" />
                  </span>
                  <span className="text-sm font-semibold">
                    {dragging
                      ? isCatalogue
                        ? "Drop your source file"
                        : "Drop to add files"
                      : files.length > 0
                        ? isCatalogue
                          ? "Choose a different source file"
                          : "Add more files"
                        : isCatalogue
                          ? "Drop one source file here, or click to choose"
                          : "Drop your files here, or click to choose"}
                  </span>
                  <span className="mt-1 text-xs text-muted-foreground">
                    PDF, JPG, PNG, WEBP, DOCX, XLSX, PPTX, TXT, MD, CSV
                  </span>
                  {/* Visually hidden, not display:none, so it stays reachable by keyboard. */}
                  <input
                    id="file-upload"
                    type="file"
                    multiple={!isCatalogue}
                    accept={ACCEPTED_TYPES}
                    onChange={onFileChange}
                    aria-invalid={!!errors.files}
                    aria-describedby={errors.files ? "files-error" : undefined}
                    className="sr-only"
                  />
                </label>
                {errors.files && (
                  <p
                    id="files-error"
                    role="alert"
                    className="rounded-lg bg-destructive/5 px-3 py-2 text-sm text-destructive"
                  >
                    {errors.files}
                  </p>
                )}
                {errors.criteria && (
                  <p
                    id="criteria-error"
                    role="alert"
                    className="rounded-lg bg-destructive/5 px-3 py-2 text-sm text-destructive"
                  >
                    This service has requirements your files don&apos;t meet yet:{" "}
                    {errors.criteria}
                  </p>
                )}
                {files.length > 0 && (
                  <>
                    <div className="flex items-center justify-between text-sm">
                      <p className="text-muted-foreground" aria-live="polite">
                        {files.length} {plural(files.length, "file", "files")}{" "}
                        added · {formatBytes(totalBytes)}
                      </p>
                      {files.length > 1 && (
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          className="text-muted-foreground"
                          onClick={() => setFiles([])}
                        >
                          Remove all
                        </Button>
                      )}
                    </div>
                    <ul className="space-y-2">
                      {files.map((f, idx) => {
                        const extension = extensionOf(f.name);
                        const printReady = PRINTABLE_TYPES.includes(extension);
                        const Icon = IMAGE_TYPES.includes(extension)
                          ? FileImage
                          : FileText;
                        // Only trust a page count that belongs to this exact file.
                        const pages =
                          !isCatalogue &&
                          estimate?.files.length === files.length &&
                          estimate.files[idx]?.name === f.name
                            ? estimate.files[idx].page_count
                            : null;
                        return (
                          <li
                            key={fileKey(f)}
                            className="flex items-center justify-between gap-2 rounded-xl border border-primary/10 bg-muted/40 px-3 py-2 text-sm"
                          >
                            <div className="flex min-w-0 items-center gap-3">
                              <Icon
                                className="h-5 w-5 shrink-0 text-muted-foreground"
                                aria-hidden="true"
                              />
                              <div className="min-w-0">
                                <p className="truncate">{f.name}</p>
                                <p className="text-xs text-muted-foreground">
                                  {extension.toUpperCase()} ·{" "}
                                  {formatBytes(f.size)}
                                  {pages !== null &&
                                    ` · ${pages} ${plural(pages, "page", "pages")}`}
                                </p>
                                <p className="flex items-center gap-1 text-xs text-success">
                                  <Check
                                    className="h-3 w-3 shrink-0"
                                    aria-hidden="true"
                                  />
                                  {isCatalogue
                                    ? "Source uploaded — the shop prepares the layout"
                                    : printReady
                                      ? "Ready to print"
                                      : "We'll convert this to PDF for you"}
                                </p>
                              </div>
                            </div>
                            <div className="flex shrink-0 items-center gap-1">
                              {printReady && (
                                <Button
                                  type="button"
                                  variant="ghost"
                                  size="sm"
                                  onClick={() =>
                                    setLocalPreview({
                                      file: f,
                                      url: URL.createObjectURL(f),
                                    })
                                  }
                                >
                                  <Eye
                                    className="mr-1 h-4 w-4"
                                    aria-hidden="true"
                                  />
                                  Preview
                                </Button>
                              )}
                              <Button
                                type="button"
                                variant="ghost"
                                size="icon"
                                className="h-8 w-8 text-destructive hover:text-destructive/80"
                                onClick={() => removeFile(idx)}
                                aria-label={`Remove ${f.name}`}
                              >
                                <Trash2
                                  className="h-4 w-4"
                                  aria-hidden="true"
                                />
                              </Button>
                            </div>
                          </li>
                        );
                      })}
                    </ul>
                  </>
                )}
              </CardContent>
            </Card>

            {!isCatalogue && (
            <Card>
              <CardHeader>
                <StepTitle step={2}>Print settings</StepTitle>
                <CardDescription>
                  {adminMode
                    ? "Choose how the files should be printed."
                    : "Just pick color and paper. Everything else is already set for you."}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-5">
                {capabilitiesQuery.isError && (
                  <div
                    role="alert"
                    className="flex items-center justify-between gap-3 rounded-md border border-destructive/30 bg-destructive/5 p-3 text-sm"
                  >
                    <span>
                      We couldn&apos;t load the print options. Check your
                      connection and try again.
                    </span>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => capabilitiesQuery.refetch()}
                    >
                      Try again
                    </Button>
                  </div>
                )}

                {/* The choices that change the price, always in view. */}
                {capabilitiesQuery.isLoading ? (
                  <div className="space-y-3">
                    {Array.from({ length: 3 }).map((_, i) => (
                      <Skeleton key={i} className="h-16 w-full" />
                    ))}
                  </div>
                ) : (
                  <SpecFields
                    section="basic"
                    capabilities={capabilities}
                    value={spec}
                    onChange={setSpec}
                  />
                )}

                {/* Price feedback right beside the choices that cause it. */}
                <div
                  className="brand-wash flex items-center justify-between gap-3 rounded-xl border border-primary/15 px-3 py-2.5 text-sm"
                  aria-live="polite"
                >
                  <div>
                    <p className="font-medium">Estimated total</p>
                    <p className="text-xs text-muted-foreground">
                      Color and paper type change the price.
                    </p>
                  </div>
                  <p className="shrink-0 text-right font-bold tabular-nums text-primary">
                    {files.length === 0 ? (
                      <span className="text-xs font-normal text-muted-foreground">
                        Add files to see it
                      </span>
                    ) : estimating || quoteQuery.isFetching ? (
                      <span className="flex items-center gap-1.5 text-xs font-normal text-muted-foreground">
                        <Loader2
                          className="h-3.5 w-3.5 animate-spin"
                          aria-hidden="true"
                        />
                        Updating…
                      </span>
                    ) : quote ? (
                      `₱${quote.subtotal_peso.toFixed(2)}`
                    ) : (
                      <span className="text-xs font-normal text-muted-foreground">
                        Not available right now
                      </span>
                    )}
                  </p>
                </div>

                <Separator />

                {/* Everything else, one tap away, with a plain summary of what is set. */}
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="min-w-0 text-sm">
                      <p className="flex items-center gap-1.5 font-medium">
                        <SlidersHorizontal
                          className="h-4 w-4 text-muted-foreground"
                          aria-hidden="true"
                        />
                        Advanced settings
                        {advancedChanged && (
                          <span className="rounded-full bg-primary/10 px-2 py-0.5 text-xs font-medium text-primary">
                            Changed
                          </span>
                        )}
                      </p>
                      <p className="text-muted-foreground">
                        {advancedChanged
                          ? advancedSummary
                          : `Already set: ${advancedSummary}. Most people don't need to change these.`}
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-1">
                      {advancedChanged && (
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          onClick={resetAdvanced}
                        >
                          <RotateCcw
                            className="mr-1 h-4 w-4"
                            aria-hidden="true"
                          />
                          Reset
                        </Button>
                      )}
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        aria-expanded={showSettings}
                        aria-controls="print-settings-panel"
                        onClick={() => setShowSettings((v) => !v)}
                      >
                        {showSettings ? "Hide" : "Show"}
                        <ChevronDown
                          className={cn(
                            "ml-1 h-4 w-4 transition-transform",
                            showSettings && "rotate-180",
                          )}
                          aria-hidden="true"
                        />
                      </Button>
                    </div>
                  </div>
                  {showSettings && !capabilitiesQuery.isLoading && (
                    <div
                      id="print-settings-panel"
                      className="rounded-md border p-3"
                    >
                      <SpecFields
                        section="advanced"
                        capabilities={capabilities}
                        value={spec}
                        onChange={setSpec}
                        showOrientation={hasImages}
                      />
                    </div>
                  )}
                </div>
              </CardContent>
            </Card>
            )}

            {adminMode && (
              <Card>
                <CardHeader>
                  <StepTitle step={customerStep}>Customer</StepTitle>
                  <CardDescription>
                    Link this order to a registered customer's account (the
                    guest details below are then skipped), or leave it empty and
                    enter walk-in details instead.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  {selectedCustomer ? (
                    <div className="flex items-center justify-between gap-2 rounded-xl border border-success/30 bg-success/5 px-3 py-2 text-sm">
                      <span className="flex min-w-0 items-center gap-2">
                        <Check
                          className="h-4 w-4 shrink-0 text-success"
                          aria-hidden="true"
                        />
                        <span className="font-medium">
                          {customerName(selectedCustomer)}
                        </span>
                        <span className="truncate text-muted-foreground">
                          {selectedCustomer.email}
                        </span>
                      </span>
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        className="h-8 w-8 shrink-0 text-muted-foreground hover:text-foreground"
                        onClick={() => setSelectedCustomer(null)}
                        aria-label="Clear selected customer"
                      >
                        <X className="h-4 w-4" aria-hidden="true" />
                      </Button>
                    </div>
                  ) : (
                    <>
                      <div className="relative">
                        <Search
                          className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground"
                          aria-hidden="true"
                        />
                        <Input
                          type="search"
                          aria-label="Search customers"
                          placeholder="Search customers by name, email or phone…"
                          value={customerSearch}
                          onChange={(e) => setCustomerSearch(e.target.value)}
                          className="pl-9"
                        />
                      </div>
                      {customersQuery.isFetching && (
                        <Skeleton className="h-10 w-full" />
                      )}
                      {customersQuery.isError && (
                        <p role="alert" className="text-sm text-destructive">
                          Couldn&apos;t search customers. Try again in a moment.
                        </p>
                      )}
                      {!customersQuery.isFetching &&
                        customersQuery.data &&
                        customersQuery.data.length > 0 && (
                          <ul className="max-h-52 divide-y overflow-auto rounded-md border">
                            {customersQuery.data.map((c) => (
                              <li key={c.id}>
                                <button
                                  type="button"
                                  onClick={() => {
                                    setSelectedCustomer(c);
                                    setCustomerSearch("");
                                  }}
                                  className="flex w-full items-center justify-between gap-2 px-3 py-2.5 text-left text-sm hover:bg-accent focus-visible:bg-accent focus-visible:outline-none"
                                >
                                  <span className="min-w-0 truncate">
                                    <span className="font-medium">
                                      {customerName(c)}
                                    </span>
                                    <span className="ml-2 text-muted-foreground">
                                      {c.email}
                                    </span>
                                  </span>
                                  {c.phone && (
                                    <span className="shrink-0 text-muted-foreground">
                                      {c.phone}
                                    </span>
                                  )}
                                </button>
                              </li>
                            ))}
                          </ul>
                        )}
                      {!customersQuery.isFetching &&
                        customersQuery.data &&
                        customersQuery.data.length === 0 &&
                        debouncedSearch.trim() && (
                          <p className="text-sm text-muted-foreground">
                            No registered customers match &ldquo;
                            {debouncedSearch.trim()}&rdquo;. Enter walk-in
                            details below instead.
                          </p>
                        )}
                    </>
                  )}
                </CardContent>
              </Card>
            )}

            {showGuestCard && (
              <GuestDetailsCard
                name={guestName}
                method={guestMethod}
                value={guestValue}
                onName={(v) => {
                  setGuestName(v);
                  setErrors((prev) => ({ ...prev, name: undefined }));
                }}
                onMethod={(v) => {
                  setGuestMethod(v);
                  setErrors((prev) => ({ ...prev, value: undefined }));
                }}
                onValue={(v) => {
                  setGuestValue(v);
                  setErrors((prev) => ({ ...prev, value: undefined }));
                }}
                step={guestStep}
                errors={{ name: errors.name, value: errors.value }}
                title={adminMode ? "Walk-in customer details" : "Your details"}
                description={
                  adminMode
                    ? "Enter the customer's details so they can track this order. Required unless you selected an account above."
                    : "No account needed. We'll use this to send you updates about your order."
                }
              />
            )}
          </div>

          {/* Stays in view on desktop so the submit button is never a long scroll away. */}
          <aside className="lg:sticky lg:top-20">
            <Card className="overflow-hidden border-primary/15 shadow-brand">
              <CardHeader className="brand-gradient text-primary-foreground">
                <CardTitle className="text-base text-white">Order summary</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <dl className="space-y-2 text-sm">
                  <div className="flex justify-between gap-4">
                    <dt className="text-muted-foreground">Files</dt>
                    <dd className="text-right font-medium">
                      {files.length > 0
                        ? `${files.length} · ${formatBytes(totalBytes)}`
                        : "None yet"}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-4">
                    <dt className="text-muted-foreground">{isCatalogue ? "Service" : "Print"}</dt>
                    <dd className="text-right font-medium">
                      {isCatalogue
                        ? selectedProduct
                          ? `${selectedProduct.name} · ${formatQuantityUnit(Number(catalogueQuantity), selectedProduct.unit_label)}`
                          : "Not selected yet"
                        : `${colorModeLabel(spec.color_mode)} · ${paperTypeLabel(spec.media_type)}`}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-4">
                    <dt className="text-muted-foreground">
                      {adminMode ? "Customer" : "Order for"}
                    </dt>
                    <dd className="min-w-0 truncate text-right font-medium">
                      {forWhom}
                    </dd>
                  </div>
                </dl>

                <Separator />

                {/* Live estimated total before the order is placed (PRD FR-16). */}
                {quotePending ? (
                  <p
                    className="flex items-center gap-2 text-sm text-muted-foreground"
                    aria-live="polite"
                  >
                    <Loader2
                      className="h-4 w-4 animate-spin"
                      aria-hidden="true"
                    />
                    {isCatalogue ? "Updating fixed price…" : estimating ? "Counting your pages…" : "Updating price…"}
                  </p>
                ) : quote ? (
                  <div className="space-y-2 rounded-xl border border-primary/20 bg-card px-4 py-3 shadow-card">
                    <div className="flex items-center justify-between gap-3">
                      <div>
                        <p className="text-xs text-muted-foreground">
                          {isCatalogue ? "Fixed total" : "Estimated total"}
                        </p>
                        <p className="text-2xl font-extrabold tabular-nums text-primary">
                          ₱{quote.subtotal_peso.toFixed(2)}
                        </p>
                      </div>
                      <p className="text-right text-xs text-muted-foreground">
                        {isCatalogue
                          ? selectedProduct
                            ? `${formatQuantityUnit(Number(catalogueQuantity), selectedProduct.unit_label)} × ${formatPeso(selectedProduct.price_peso)}`
                            : "Choose a service"
                          : <>
                              {totalPages} {plural(totalPages, "page", "pages")} ×{" "}
                              {spec.copies} {plural(Number(spec.copies), "copy", "copies")}
                              <br />
                              {colorModeLabel(spec.color_mode)} ·{" "}
                              {spec.sides === "none" ? "one side" : "both sides"}
                            </>}
                      </p>
                    </div>
                    {(quote.discount_total ?? 0) > 0 && (
                      <div className="space-y-1 border-t pt-2 text-xs">
                        <div className="flex justify-between gap-3"><span className="text-muted-foreground">Subtotal</span><span className="tabular-nums">{formatPeso(quote.gross_subtotal_peso ?? quote.subtotal_peso)}</span></div>
                        <div className="flex justify-between gap-3 font-semibold text-success"><span>Promotion discount</span><span className="tabular-nums">−{formatPeso(quote.discount_total_peso ?? 0)}</span></div>
                      </div>
                    )}
                    {b1t1Note && (
                      <p className="flex items-start gap-1.5 text-xs font-semibold text-success">
                        <Gift className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                        {b1t1Note}
                      </p>
                    )}
                    <QuoteBreakdown
                      lines={quote.lines}
                      className="pt-1"
                      bonusQuantity={quote.bonus_quantity ?? 0}
                    />
                    {quote.min_partial_peso < quote.subtotal_peso && (
                      <p className="text-xs text-muted-foreground">
                        Minimum down payment: ₱{quote.min_partial_peso.toFixed(2)}
                      </p>
                    )}
                  </div>
                ) : isCatalogue ? (
                  <p className="text-sm text-muted-foreground">
                    {catalogueQuoteQuery.isError
                      ? "We couldn't load the fixed price. Try again in the service card before placing the order."
                      : "Choose a service and valid quantity to see your fixed price."}
                  </p>
                ) : files.length > 0 ? (
                  <p className="text-sm text-muted-foreground">
                    We couldn&apos;t preview the price just now. You can still
                    place your order.
                  </p>
                ) : (
                  <p className="text-sm text-muted-foreground">
                    Add a file and your price shows up here.
                  </p>
                )}

                {/* A checklist replaces "still needed": always clear what is left, never a surprise. */}
                <ul className="space-y-1.5 text-sm" aria-label="Order checklist">
                  {checklist.map((item) => (
                    <li
                      key={item.label}
                      className={cn(
                        "flex items-center gap-2",
                        item.done
                          ? "text-foreground"
                          : "text-muted-foreground",
                      )}
                    >
                      {item.done ? (
                        <Check
                          className="h-4 w-4 text-success"
                          aria-hidden="true"
                        />
                      ) : (
                        <Circle className="h-4 w-4" aria-hidden="true" />
                      )}
                      {item.label}
                    </li>
                  ))}
                </ul>

                <div className="space-y-2">
                  <Button
                    type="submit"
                    variant="gold"
                    className="w-full"
                    disabled={isSubmitting || quotePending}
                  >
                    {isSubmitting && (
                      <Loader2
                        className="mr-2 h-4 w-4 animate-spin"
                        aria-hidden="true"
                      />
                    )}
                    {isSubmitting
                      ? uploadPct !== null && uploadPct < 100
                        ? `Uploading ${uploadPct}%`
                        : "Submitting…"
                      : adminMode
                        ? "Create order"
                        : quote?.subtotal_peso === 0
                          ? "Place free order"
                          : "Place order"}
                  </Button>
                  {isSubmitting && uploadPct !== null && (
                    <div
                      role="progressbar"
                      aria-label="Upload progress"
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-valuenow={uploadPct}
                      className="h-1.5 overflow-hidden rounded-full bg-primary/15"
                    >
                      <div
                        className="h-full bg-primary transition-[width]"
                        style={{ width: `${uploadPct}%` }}
                      />
                    </div>
                  )}
                  {!adminMode && !isSubmitting && (
                    <p className="text-center text-xs text-muted-foreground">
                      {readyToOrder
                        ? "That's everything. A person will review your files before anything prints."
                        : "A person reviews every job before it prints."}
                    </p>
                  )}
                  <Button
                    type="button"
                    variant="outline"
                    className="w-full"
                    disabled={isSubmitting}
                    onClick={() => navigate(adminMode ? "/admin" : "/")}
                  >
                    Cancel
                  </Button>
                </div>
              </CardContent>
            </Card>
          </aside>
        </div>
      </form>

      <Dialog
        open={!!localPreview}
        onOpenChange={(next) => {
          if (!next) setLocalPreview(null);
        }}
      >
        <DialogContent className="max-w-4xl">
          <DialogHeader>
            <DialogTitle className="truncate text-base">
              {localPreview?.file.name}
            </DialogTitle>
            <DialogDescription className="sr-only">
              Preview of the selected file
            </DialogDescription>
          </DialogHeader>
          <div className="max-h-[70vh] overflow-auto rounded-md bg-muted/40">
            {localPreview?.file.name.toLowerCase().endsWith(".pdf") ? (
              <iframe
                src={localPreview.url}
                title={localPreview.file.name}
                className="h-[70vh] w-full"
              />
            ) : localPreview ? (
              <div className="flex justify-center p-4">
                <img
                  src={localPreview.url}
                  alt={localPreview.file.name}
                  className="max-h-[65vh] object-contain"
                />
              </div>
            ) : null}
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}