export type OrderStatus =
  | "draft"
  | "awaiting_payment"
  | "pending_review"
  | "revision_requested"
  | "approved_queued"
  | "printing"
  | "on_hold"
  | "printed_ready"
  /** The printer (or its queue) dropped the job — nothing was printed. */
  | "print_cancelled"
  | "rejected"
  | "cancelled"
  | "completed";

export type ProcessingStatus = "pending" | "processing" | "ready" | "failed";

export type FileVariant = "original" | "edited" | "final";

export type PageColorMode = "color" | "mono";
export type PrintColorMode = PageColorMode | "auto";

export interface ColorAnalysisPage {
  page: number;
  mode: PageColorMode;
  analyzed: boolean;
  color_ratio: number;
  max_chroma: number;
  confidence: string;
}

export interface ColorAnalysis {
  version?: number;
  dpi?: number;
  source?: string;
  pages: ColorAnalysisPage[];
  complete: boolean;
  warning: string;
  note?: string;
}

export interface EffectivePageMode {
  page: number;
  mode: PageColorMode;
}

export interface PrintSettingsSnapshot {
  colorMode?: PageColorMode;
  copies?: number;
  [key: string]: unknown;
}

export interface PrintSpecification {
  id?: number;
  order_file?: number | null;
  media_size: string;
  media_type: string;
  color_mode: PrintColorMode;
  sides: "none" | "long" | "short";
  print_quality: "draft" | "normal" | "high";
  copies: number;
  borderless: boolean;
  /** Portrait | Landscape — applies to picture files (the shop rotates them). */
  orientation: "portrait" | "landscape";
  source: string;
  reverse_order: boolean;
  collate: boolean;
  free_text_instructions?: string;
}

export interface OrderFileVersion {
  id: number;
  version_number: number;
  version_label: string;
  file_name: string;
  file_type: "pdf" | "image" | "document";
  content_type: string;
  size: number;
  page_count: number;
  file: string;
  created_at: string;
}

export interface OrderFile {
  id: number;
  file_name: string;
  file_type: "pdf" | "image" | "document";
  content_type: string;
  size: number;
  page_count: number;
  edit_actions: { action: string; [key: string]: unknown }[];
  has_edits: boolean;
  file: string;
  edited_file: string | null;
  /** Admin-prepared file (page selection / converted document). */
  final_file: string | null;
  has_final_file: boolean;
  processing_status: ProcessingStatus;
  processing_error_code: string;
  /** True when the shop swapped this upload for a print-ready version. */
  replaced_by_admin: boolean;
  /** True when the shop rendered this document into a printable PDF. */
  rendered_by_admin: boolean;
  /** Customer re-upload counter — 1 = the original upload. */
  current_version: number;
  /** Older uploads, kept when the customer revises a file. */
  versions: OrderFileVersion[];
  /** Pages the admin chose to print; empty means "the whole document". */
  page_selection: number[];
  selected_pages: number[];
  selected_page_count: number;
  page_selection_label: string;
  page_selection_active: boolean;
  /** False for documents the shop must render or convert before printing. */
  print_ready: boolean;
  /** e.g. "595×841 mm sheet, 566×813 mm printable area (5 mm margins)". */
  print_area: string;
  color_analysis: ColorAnalysis;
  color_page_overrides: Record<string, PageColorMode>;
  effective_page_modes: EffectivePageMode[];
  detected_color_pages: number;
  detected_mono_pages: number;
  unanalyzed_pages: number;
  specification?: PrintSpecification;
  uploaded_at: string;
}

export interface OrderHistory {
  id: number;
  from_status: string;
  to_status: OrderStatus;
  to_status_display: string;
  note: string;
  created_at: string;
}

export interface OrderPayment {
  id: number;
  amount: number;
  method: string;
  status: string;
  paid_at: string | null;
  refund_status: string;
  created_at: string;
}

export interface PrintJob {
  id: number;
  epson_job_id: string;
  file_name: string | null;
  order_file: number | null;
  printer_name: string;
  print_mode: string;
  status: string;
  status_display: string;
  epson_status: string;
  pages_printed: number;
  /** Pages sent for this run (empty = every page). */
  pages_snapshot: number[];
  pages_label: string;
  print_settings_snapshot: PrintSettingsSnapshot;
  run_id: string;
  segment_index: number;
  copy_index: number;
  segment_count: number;
  is_reprint: boolean;
  /** True when the printer dropped the job rather than the shop or client. */
  is_printer_cancelled: boolean;
  error_message: string;
  submitted_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export type OrderMode = "custom" | "catalogue";

/** MIME types the backend criteria engine accepts for required_file_type rules. */
export const CRITERIA_ALLOWED_MIME_TYPES = [
  "image/jpeg",
  "image/png",
  "image/webp",
  "image/gif",
  "application/pdf",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  "application/vnd.openxmlformats-officedocument.presentationml.presentation",
  "text/plain",
  "text/markdown",
  "text/csv",
] as const;

export type CriteriaOrderField =
  | "guest_name"
  | "guest_contact_method"
  | "guest_contact_value"
  | "instructions";

/**
 * One admin-configurable pre-order rule. Mirrors apps/common/criteria.py —
 * at most one rule of each type may be attached to a product or promotion.
 */
export type ValidationCriterion =
  | { type: "minimum_files"; value: number; message?: string }
  | { type: "required_file_type"; accept: string[]; message?: string }
  | { type: "minimum_file_size"; bytes: number; message?: string }
  | { type: "maximum_file_size"; bytes: number; message?: string }
  | { type: "min_resolution"; width: number; height: number; message?: string }
  | { type: "required_fields"; fields: CriteriaOrderField[]; message?: string };

export type ValidationCriterionType = ValidationCriterion["type"];

/** One unmet rule inside the backend's `criteria_not_met` 400 body. */
export interface CriterionFailure {
  type: ValidationCriterionType | string;
  required: unknown;
  actual: unknown;
  hint: string;
}

/** Server-merged criteria delivered with every quote response. */
export interface QuoteCriteria {
  rules: ValidationCriterion[];
  hints: string[];
}

export type CatalogueDefaultSpec = Partial<
  Omit<PrintSpecification, "id" | "order_file" | "free_text_instructions">
>;

/** A fixed-price service managed by the shop. Prices are stored in centavos. */
export interface CatalogueProduct {
  id: number;
  slug: string;
  name: string;
  description: string;
  cover_image_url: string | null;
  category: string;
  price: number;
  price_peso: number;
  unit_label: string;
  min_quantity: number;
  max_quantity: number | null;
  is_active: boolean;
  is_featured: boolean;
  display_order: number;
  default_spec: CatalogueDefaultSpec;
  validation_criteria: ValidationCriterion[];
  instructions: string;
  created_at: string;
  updated_at: string;
}

/** Mutable fields accepted by the admin catalogue create/update endpoints. */
export interface CatalogueProductPayload {
  name: string;
  description: string;
  category: string;
  price: number;
  unit_label: string;
  min_quantity: number;
  max_quantity: number | null;
  is_active: boolean;
  is_featured: boolean;
  display_order: number;
  default_spec: CatalogueDefaultSpec;
  validation_criteria: ValidationCriterion[];
  instructions: string;
  /** New upload, null to remove, or omitted to keep the current cover. */
  cover_image?: File | null;
}

export interface Order {
  id: number;
  tracking_id: string;
  order_mode: OrderMode;
  catalogue_product: number | null;
  product_name_snapshot: string | null;
  product_unit_price_snapshot: number | null;
  product_unit_label_snapshot: string | null;
  product_instructions_snapshot: string | null;
  product_min_quantity_snapshot: number | null;
  product_max_quantity_snapshot: number | null;
  product_quantity: number | null;
  status: OrderStatus;
  status_display: string;
  processing_status: ProcessingStatus;
  processing_error_code: string;
  /** Staff-only diagnostics; absent from customer list responses. */
  processing_attempts?: number;
  processing_completed_at?: string | null;
  payment_type: string;
  payment_method: "" | "qrph" | "pickup" | "cash";
  client_name: string;
  guest_name: string;
  guest_contact_method: string;
  guest_contact_value: string;
  subtotal: number;
  subtotal_peso: number;
  gross_subtotal?: number;
  gross_subtotal_peso?: number;
  discount_total?: number;
  discount_total_peso?: number;
  promotions?: OrderPromotionSnapshot[];
  quote_breakdown: QuoteLine[];
  min_partial_peso: number;
  amount_paid: number;
  amount_paid_peso: number;
  balance_due: number;
  balance_due_peso: number;
  admin_notes: string;
  revision_note: string;
  reprint_count: number;
  files: OrderFile[];
  history: OrderHistory[];
  payments: OrderPayment[];
  print_jobs?: PrintJob[];
  created_at: string;
  approved_at: string | null;
  completed_at: string | null;
}

export interface OrderFileSummary {
  id: number;
  file_name: string;
  file_type: "pdf" | "image" | "document";
  page_count: number;
  processing_status: ProcessingStatus;
  processing_error_code: string;
  has_final_file: boolean;
  replaced_by_admin: boolean;
  rendered_by_admin: boolean;
  current_version: number;
  selected_page_count: number;
  page_selection_active: boolean;
  print_ready: boolean;
}

export interface CustomerOrderListItem {
  id: number;
  tracking_id: string;
  status: OrderStatus;
  status_display: string;
  order_mode: OrderMode;
  payment_type: string;
  payment_method: "" | "qrph" | "pickup" | "cash";
  client_name: string;
  subtotal: number;
  subtotal_peso: number;
  gross_subtotal?: number;
  gross_subtotal_peso?: number;
  discount_total?: number;
  discount_total_peso?: number;
  amount_paid: number;
  amount_paid_peso: number;
  balance_due: number;
  balance_due_peso: number;
  product_name_snapshot: string | null;
  processing_status: ProcessingStatus;
  processing_error_code: string;
  file_count: number;
  created_at: string;
  approved_at: string | null;
  completed_at: string | null;
}

export interface AdminOrderListItem extends Omit<CustomerOrderListItem, "file_count"> {
  guest_name: string;
  guest_contact_method: string;
  quote_breakdown: QuoteLine[];
  revision_note: string;
  reprint_count: number;
  catalogue_product: number | null;
  product_unit_price_snapshot: number | null;
  product_unit_label_snapshot: string | null;
  product_instructions_snapshot: string | null;
  product_min_quantity_snapshot: number | null;
  product_max_quantity_snapshot: number | null;
  product_quantity: number | null;
  files: OrderFileSummary[];
}

export interface QuoteLine {
  label: string;
  /** Optional for historical custom quote snapshots saved before catalogue mode. */
  kind?: "custom" | "catalogue" | "promotion" | "buy1take1";
  color_mode: PageColorMode | null;
  pages: number | null;
  copies: number | null;
  unit_price: number;
  unit_price_peso: number;
  sides: number | null;
  amount: number;
  amount_peso: number;
  quantity?: number | null;
  unit_label?: string | null;
  product_id?: number | null;
}

export interface Quote {
  lines: QuoteLine[];
  gross_subtotal?: number;
  gross_subtotal_peso?: number;
  discount_total?: number;
  discount_total_peso?: number;
  applied_promotions?: AppliedPromotion[];
  subtotal: number;
  subtotal_peso: number;
  min_partial_peso: number;
  /** Buy 1 Take 1: pieces the customer typed, and the extra ones we print free. */
  paid_quantity?: number;
  bonus_quantity?: number;
  delivered_quantity?: number;
  /** Merged product+promotion requirements; present on catalogue/custom quotes. */
  criteria?: QuoteCriteria | null;
}

export interface AppliedPromotion {
  id: number;
  slug?: string;
  name: string;
  benefit_type?: string;
  /** Pieces handed away; only sent for the quantity-based benefits. */
  free_units?: number;
  /** Buy 1 Take 1 pieces bought per free piece; only sent for that benefit. */
  b1t1_quantity_threshold?: number;
  discount_amount: number;
  discount_peso: number;
  code?: string;
}

export interface OrderPromotionSnapshot {
  id: number;
  promotion: number;
  name_snapshot: string;
  benefit_type_snapshot: string;
  value_snapshot: number;
  discount_amount: number;
  snapshot: Record<string, unknown>;
  created_at: string;
}

/** Benefit kinds the pricing engine knows how to discount. */
export type PromotionBenefitType = "percentage" | "fixed_amount" | "free_product" | "buy1take1";

export interface Promotion {
  id: number;
  name: string;
  slug: string;
  description: string;
  benefit_type: PromotionBenefitType;
  value: number;
  free_product: number | null;
  free_quantity: number;
  /** Buy 1 Take 1: pieces bought per free piece (1 = buy one, get one free). */
  b1t1_quantity_threshold: number;
  eligible_product: number | null;
  eligible_category: string;
  min_spend: number;
  min_quantity: number;
  starts_at: string | null;
  ends_at: string | null;
  requires_code: boolean;
  requires_email_verified: boolean;
  is_featured: boolean;
  landing_title: string;
  landing_message: string;
  banner_text: string;
  terms_text: string;
  cta_label: string;
  validation_criteria: ValidationCriterion[];
  is_live: boolean;
  remaining?: number | null;
  /**
   * Codes the admin chose to publish for this offer. Present on the public
   * endpoints; a code-required offer with an empty list means every code for it
   * is private and has to reach the customer some other way.
   */
  public_codes?: string[];
}

export interface PromotionCode {
  id: number;
  promotion: number;
  code: string;
  is_active: boolean;
  /** Listed on the offer page and applied automatically at checkout when true. */
  is_public: boolean;
  max_redemptions: number | null;
  redemption_count: number;
  created_at: string;
}

export interface AdminPromotion extends Promotion {
  status: "draft" | "active" | "paused" | "ended";
  total_redemption_limit: number | null;
  per_customer_limit: number;
  budget_amount: number | null;
  redemption_count: number;
  budget_used: number;
  remaining_budget: number | null;
  codes: PromotionCode[];
  created_at: string;
  updated_at: string;
}

export interface PromotionRedemption {
  id: number;
  promotion: number;
  order: number;
  order_tracking_id: string;
  customer_email: string;
  status: "reserved" | "redeemed" | "released";
  discount_amount: number;
  /** Pieces handed away by this claim; the Buy 1 Take 1 per-customer budget is spent in these. */
  free_units: number;
  reserved_at: string;
  redeemed_at: string | null;
  released_at: string | null;
}

export interface Capabilities {
  printMode: string;
  colorModes: string[];
  resolutions: number[];
  paperSizes: {
    paperSize: string;
    paperTypes: {
      paperType: string;
      borderless: boolean;
      paperSources: string[];
      printQualities: string[];
      doubleSided: boolean;
    }[];
  }[];
}

export interface CurrentUser {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  phone: string;
  role: "client" | "approver" | "admin";
  is_shop_admin: boolean;
  /** True for the approver role: may work the review queue, not config. */
  is_approver: boolean;
  /** Admins *and* approvers — everyone who may review/print orders. */
  can_review_orders: boolean;
  email_verified: boolean;
  marketing_opt_in: boolean;
  signup_source: string;
  signup_campaign: string;
}

/** One shop-side account as the owner sees it in user management. */
export interface StaffUser {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  phone: string;
  role: "approver" | "admin";
  role_display: string;
  is_active: boolean;
  is_staff: boolean;
  is_superuser: boolean;
  is_approver: boolean;
  is_shop_admin: boolean;
  date_joined: string;
  last_login: string | null;
}

/** Payload for POST /admin/users/ and PATCH /admin/users/<id>/. */
export interface StaffUserPayload {
  email?: string;
  first_name?: string;
  last_name?: string;
  phone?: string;
  role: "approver" | "admin";
  password?: string;
  is_active?: boolean;
}

export interface SetupStatus {
  needs_setup: boolean;
}

export interface EpsonStatus {
  mock_mode: boolean;
  client_configured: boolean;
  redirect_uri: string;
  device_connected: boolean;
  refresh_token_source: "database" | "environment" | "none";
}

export interface EpsonAuthUrl {
  authorization_url: string;
  redirect_uri: string;
  state: string;
}

export interface PriceRule {
  id: number;
  media_size: string;
  media_type: string;
  color_mode: string;
  print_quality: string;
  price_per_page: number;
  price_per_page_peso: number;
  effective_date: string;
  is_active: boolean;
}

export type PreviewBlock =
  | { type: "heading"; level: number; text: string }
  | { type: "paragraph"; text: string }
  | { type: "spacer"; text: string }
  | { type: "table"; label?: string; rows: string[][] }
  | { type: "slide"; label: string; title: string; items: string[] };

export interface DocumentPreview {
  kind: "document" | "spreadsheet" | "slides" | "text";
  format: string;
  blocks: PreviewBlock[];
  truncated: boolean;
  block_count: number;
  file_name: string;
  page_count: number;
}

export interface TrackResult {
  id: number;
  tracking_id: string;
  status: OrderStatus;
  status_display: string;
  client_name: string;
  subtotal_peso: number;
  amount_paid_peso: number;
  balance_due_peso: number;
  reprint_count: number;
  files: { id: number; file_name: string; page_count: number; file_type: string;
           /** 1 = the original upload; >1 means the client replaced it. */
           current_version?: number }[];
  history: { to_status: OrderStatus; to_status_display: string; note: string; created_at: string }[];
  created_at: string;
  updated_at: string;
}

export interface ShopPaymentSettings {
  allow_pay_on_pickup: boolean;
  updated_at?: string;
}

/** GET/PUT /pricing/settings/ — the admin-editable global pricing knobs. */
export interface PricingSettings {
  duplex_discount_factor: number;
  min_partial_percent: number;
  fallback_price_per_side: number;
  fallback_price_per_side_peso: number;
  updated_at?: string;
}

/** One entry of POST /orders/estimate/ — a counted upload (never persisted). */
export interface EstimateFile {
  name: string;
  file_type: "pdf" | "image" | "document";
  page_count: number;
  size: number;
  print_ready: boolean;
  color_analysis: ColorAnalysis;
}

export interface EstimateResponse {
  files: EstimateFile[];
  total_pages: number;
}

/** Paginated shape DefaultRouter + PageNumberPagination returns for lists. */
export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface CheckoutResponse {
  method: "qrph" | "pickup";
  detail?: string;
  payment_id?: number;
  amount?: number;
  amount_peso?: number;
  payment_type?: string;
  qr_image_url?: string;
  expires_at?: string | null;
  status?: string;
  mock_mode?: boolean;
  order?: Order;
}

/** One row of the append-only sales ledger (GET /payments/sales/). */
export interface SalesEntry {
  id: number;
  kind: "payment" | "refund";
  /** Centavos; always positive. `kind` carries the sign (+payment / −refund). */
  amount: number;
  amount_peso: number;
  method: string;
  /** Snapshotted tracking id — survives even if the order is later deleted. */
  tracking_id: string;
  /** Null once the linked order has been hard-deleted (SET_NULL). */
  order_id: number | null;
  reason: string;
  occurred_at: string;
}

/** Net totals for a single payment method over the selected range. */
export interface SalesMethodTotal {
  method: string;
  /** Centavos. */
  gross: number;
  refunds: number;
  net: number;
  count: number;
}

/** One day of the daily series (zero-filled for days with no sales). */
export interface SalesDailyPoint {
  date: string;
  /** Centavos. */
  gross: number;
  refunds: number;
  net: number;
}

/** Shop-admin sales overview, read from the append-only SalesEntry ledger. */
export interface SalesDashboard {
  /** Inclusive query window, YYYY-MM-DD. */
  from: string;
  to: string;
  /** Centavos — the raw amount the ledger keeps; divide by 100 for pesos. */
  gross: number;
  refunds: number;
  net: number;
  payment_count: number;
  refund_count: number;
  /** Distinct orders that paid in this window. */
  paid_orders: number;
  methods: SalesMethodTotal[];
  daily: SalesDailyPoint[];
  /** Latest ledger rows for the window. */
  recent: SalesEntry[];
}

export interface CustomerOption {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  phone: string;
}

export interface CustomerRecord extends CustomerOption {
  facebook_handle: string;
  is_active: boolean;
  date_joined: string;
  last_login: string | null;
  order_count: number;
  last_order_at: string | null;
}

export interface CustomerDirectoryPage {
  page: number;
  page_size: number;
  count: number;
  num_pages: number;
  has_next: boolean;
  has_previous: boolean;
  results: CustomerRecord[];
}
