import { request } from "./client"
import type { ContractorPrice, PricelistStructure } from "@/types/api"

export interface ContractorMapMatchPartial {
  material_name: string
  supplier_name: string | null
  supplier_price: number | null
  confidence: number | null
  status: string
  unit_mismatch?: boolean
}

export const contractor = {
  list: (projectId: string) =>
    request<ContractorPrice[]>(`/projects/${encodeURIComponent(projectId)}/contractor-prices`),
  batchUpdate: (projectId: string, prices: { smeta_item_id: string; price: number | null }[]) =>
    request<ContractorPrice[]>(`/projects/${encodeURIComponent(projectId)}/contractor-prices`, {
      method: "PUT",
      body: JSON.stringify({ prices }),
    }),
  updateOne: (projectId: string, smeta_item_id: string, price: number | null) =>
    request<ContractorPrice>(
      `/projects/${encodeURIComponent(projectId)}/contractor-prices/${encodeURIComponent(smeta_item_id)}`,
      {
        method: "PUT",
        body: JSON.stringify({ price }),
      }
    ),
  uploadPricelist: (projectId: string, file: File) => {
    const fd = new FormData()
    fd.append("file", file)
    return request<{
      upload_id: string
      filename: string
      is_rfq_template?: boolean
      imported_count?: number
    }>(
      `/projects/${encodeURIComponent(projectId)}/contractor-pricelist/upload`,
      { method: "POST", headers: {}, body: fd }
    )
  },
  detectStructure: (projectId: string) =>
    request<PricelistStructure>(
      `/projects/${encodeURIComponent(projectId)}/contractor-pricelist/detect`,
      { method: "POST" }
    ),
  mapPricelist: (projectId: string, structure: PricelistStructure) =>
    request<{ task_id: string }>(
      `/projects/${encodeURIComponent(projectId)}/contractor-pricelist/map`,
      {
        method: "POST",
        body: JSON.stringify({ structure }),
      }
    ),
  mapStatus: (projectId: string, taskId: string) =>
    request<{
      status: string
      progress: number
      total: number
      matches: ContractorMapMatchPartial[]
      error?: string
    }>(
      `/projects/${encodeURIComponent(projectId)}/contractor-pricelist/map/status?task_id=${encodeURIComponent(taskId)}`
    ),
}
