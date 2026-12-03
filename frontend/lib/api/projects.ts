import { request } from "./client"
import type { Project, ProjectDetail, TaxRegime } from "@/types/api"

export interface ProjectUpdatePayload {
  name?: string
  description?: string
  target_margin_pct?: number
  tax_regime?: TaxRegime
  tax_rate_pct?: number
  overhead_pct?: number
  extra_costs?: number
}

export const projects = {
  list: () => request<Project[]>("/projects"),
  get: (id: string) => request<ProjectDetail>(`/projects/${encodeURIComponent(id)}`),
  create: (data: { name: string; description: string }) =>
    request<Project>("/projects", { method: "POST", body: JSON.stringify(data) }),
  update: (id: string, data: ProjectUpdatePayload) =>
    request<Project>(`/projects/${encodeURIComponent(id)}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  delete: (id: string) => request<void>(`/projects/${encodeURIComponent(id)}`, { method: "DELETE" }),
}
