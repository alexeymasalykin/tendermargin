import { request } from "./client"
import type { PricelistMatch, PricelistStructure } from "@/types/api"

export const pricelist = {
  upload: (projectId: string, file: File) => {
    const fd = new FormData()
    fd.append("file", file)
    return request<{ upload_id: string; filename: string }>(
      `/projects/${encodeURIComponent(projectId)}/pricelist/upload`,
      { method: "POST", headers: {}, body: fd }
    )
  },
  detectStructure: (projectId: string) =>
    request<PricelistStructure>(
      `/projects/${encodeURIComponent(projectId)}/pricelist/detect-structure`,
      { method: "POST" }
    ),
  map: (projectId: string, structure: PricelistStructure) =>
    request<{ task_id: string }>(
      `/projects/${encodeURIComponent(projectId)}/pricelist/map`,
      {
        method: "POST",
        body: JSON.stringify({ structure }),
      }
    ),
  mapStatus: (projectId: string, taskId: string) =>
    request<{ status: string; progress: number; total: number; matches: unknown[]; error?: string }>(
      `/projects/${encodeURIComponent(projectId)}/pricelist/map/status?task_id=${encodeURIComponent(taskId)}`
    ),
  matches: (projectId: string) =>
    request<PricelistMatch[]>(`/projects/${encodeURIComponent(projectId)}/pricelist/matches`),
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
