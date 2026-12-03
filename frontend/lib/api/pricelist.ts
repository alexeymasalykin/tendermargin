import { request } from "./client"
import type { PricelistMatch, PricelistStructure, PricelistUpload } from "@/types/api"

export const pricelist = {
  uploads: (projectId: string) =>
    request<PricelistUpload[]>(`/projects/${encodeURIComponent(projectId)}/pricelist/uploads`),
  deleteUpload: (projectId: string, uploadId: string) =>
    request<void>(
      `/projects/${encodeURIComponent(projectId)}/pricelist/uploads/${encodeURIComponent(uploadId)}`,
      { method: "DELETE" }
    ),
  upload: (projectId: string, file: File, supplierLabel?: string) => {
    const fd = new FormData()
    fd.append("file", file)
    if (supplierLabel?.trim()) {
      fd.append("supplier_label", supplierLabel.trim())
    }
    return request<{
      upload_id: string
      filename: string
      supplier_label: string
      is_rfq_template?: boolean
      imported_count?: number
    }>(
      `/projects/${encodeURIComponent(projectId)}/pricelist/upload`,
      { method: "POST", headers: {}, body: fd }
    )
  },
  detectStructure: (projectId: string, uploadId?: string) => {
    const qs = uploadId ? `?upload_id=${encodeURIComponent(uploadId)}` : ""
    return request<PricelistStructure>(
      `/projects/${encodeURIComponent(projectId)}/pricelist/detect-structure${qs}`,
      { method: "POST" }
    )
  },
  map: (projectId: string, structure: PricelistStructure, uploadId?: string) =>
    request<{ task_id: string }>(
      `/projects/${encodeURIComponent(projectId)}/pricelist/map`,
      {
        method: "POST",
        body: JSON.stringify({ structure, upload_id: uploadId ?? null }),
      }
    ),
  mapStatus: (projectId: string, taskId: string) =>
    request<{ status: string; progress: number; total: number; matches: unknown[]; error?: string }>(
      `/projects/${encodeURIComponent(projectId)}/pricelist/map/status?task_id=${encodeURIComponent(taskId)}`
    ),
  matches: (projectId: string) =>
    request<PricelistMatch[]>(`/projects/${encodeURIComponent(projectId)}/pricelist/matches`),
  selectMatch: (projectId: string, matchId: string) =>
    request<PricelistMatch>(
      `/projects/${encodeURIComponent(projectId)}/pricelist/matches/${encodeURIComponent(matchId)}/select`,
      { method: "POST" }
    ),
  updateMatches: (
    projectId: string,
    updates: {
      id: string
      supplier_price?: number
      status?: "pending" | "accepted" | "manual" | "rejected"
      clear_price?: boolean
    }[]
  ) =>
    request<PricelistMatch[]>(
      `/projects/${encodeURIComponent(projectId)}/pricelist/matches`,
      {
        method: "PUT",
        body: JSON.stringify({ updates }),
      }
    ),
}
