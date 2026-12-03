export interface User {
  id: string
  email: string
  name: string
}

export type TaxRegime = "osno" | "usn_income" | "usn_profit"

export interface Project {
  id: string
  name: string
  description: string
  target_margin_pct?: number
  tax_regime?: TaxRegime
  tax_rate_pct?: number
  overhead_pct?: number
  extra_costs?: number
  created_at: string
  updated_at: string
}

export type StepStatus = "not_started" | "in_progress" | "completed"

export interface ProjectProgress {
  smeta: { status: StepStatus; item_count?: number; total_sum?: number }
  materials: { status: StepStatus; filled?: number; total?: number }
  contractor: { status: StepStatus; filled?: number; total?: number }
  pricelist: { status: StepStatus }
  margin: { available: boolean; margin_pct?: number }
}

export interface ProjectDetail extends Project {
  progress: ProjectProgress
}

export interface SmetaParseStatus {
  status: "none" | "pending" | "processing" | "completed" | "failed"
  upload_id: string | null
  filename: string | null
  item_count: number
  total_sum: number
  error: string | null
}

export interface SmetaItem {
  id: string
  number: number
  code: string
  name: string
  unit: string
  quantity: number
  unit_price: number
  total_price: number
  item_type: "work" | "material" | "equipment" | "mechanism" | "unknown"
  section: string
}

export interface SmetaAnomaly {
  item_id: string
  item_number: number
  item_name: string
  unit: string
  quantity: number
  total_price: number
  kind: string
  severity: "high" | "medium"
  title: string
  detail: string
}

export interface SmetaAnomaliesResponse {
  total: number
  high: number
  medium: number
  anomalies: SmetaAnomaly[]
}

export interface Material {
  id: string
  name: string
  unit: string
  quantity: number
  smeta_total: number
  supplier_price: number | null
  supplier_total: number | null
}

export interface ContractorPrice {
  id: string
  smeta_item_id: string
  fsnb_code: string
  name: string
  unit: string
  quantity: number
  ceiling_total: number
  price: number | null
  total: number | null
}

export interface PricelistStructure {
  header_row: number
  name_col: number
  price_col: number
  unit_col: number | null
  vat_included: boolean
  vat_rate: number
  preview_rows?: string[][]
  name_column?: string | null
  unit_column?: string | null
  price_column?: string | null
  raw_columns?: string[]
  extra?: Record<string, unknown>
}

export interface PricelistUpload {
  id: string
  filename: string
  supplier_label: string
  match_count: number
  created_at: string
}

export interface PricelistMatch {
  id: string
  material_id: string
  pricelist_upload_id?: string | null
  supplier_label?: string
  material_name: string
  material_unit?: string
  supplier_name: string | null
  supplier_price: number | null
  confidence: number | null
  status: "pending" | "accepted" | "manual" | "rejected"
  unit_mismatch?: boolean
  is_selected?: boolean
}

export interface MarginItem {
  name: string
  code: string
  item_type: string
  unit: string
  quantity: number
  ceiling_price: number
  cost_price: number
  margin: number
  margin_pct: number
  status: "green" | "yellow" | "red" | "loss"
  has_price: boolean
}

export interface SectionSummary {
  section: string
  item_count: number
  ceiling: number
  cost: number
  margin: number
  margin_pct: number
}

export interface MarginResult {
  total_ceiling: number
  total_cost: number
  total_margin: number
  margin_pct: number
  min_profit: number
  max_discount_pct: number
  floor_price: number
  direct_cost: number
  overhead_cost: number
  tax_amount: number
  target_margin_pct: number
  tax_regime: TaxRegime
  tax_rate_pct: number
  overhead_pct: number
  extra_costs: number
  priced_ceiling: number
  coverage_pct: number
  unpriced_count: number
  work_ceiling: number
  work_cost: number
  work_margin: number
  material_ceiling: number
  material_cost: number
  material_margin: number
  sections: SectionSummary[]
  items: MarginItem[]
}

export type MarginStatus = "green" | "yellow" | "red" | "loss"

export interface ContractorLibraryItem {
  id: string
  fsnb_code: string
  name: string
  unit: string
  price: number | null
  updated_at: string
}

export interface SupplierLibraryItem {
  id: string
  normalized_name: string
  supplier_name: string
  unit: string
  price: number
  source: string
  updated_at: string
}

export interface ApiError {
  detail: string
  status?: number
}
