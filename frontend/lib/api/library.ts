import { request } from "./client"
import type { ContractorLibraryItem, SupplierLibraryItem } from "@/types/api"

export const library = {
  listContractor: (q?: string) => {
    const qs = q?.trim() ? `?q=${encodeURIComponent(q.trim())}` : ""
    return request<ContractorLibraryItem[]>(`/library/contractor${qs}`)
  },
  upsertContractor: (data: { fsnb_code: string; name: string; unit: string; price: number }) =>
    request<ContractorLibraryItem>("/library/contractor", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  updateContractor: (id: string, data: { name?: string; unit?: string; price?: number }) =>
    request<ContractorLibraryItem>(`/library/contractor/${encodeURIComponent(id)}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  deleteContractor: (id: string) =>
    request<void>(`/library/contractor/${encodeURIComponent(id)}`, { method: "DELETE" }),

  listSupplier: (q?: string) => {
    const qs = q?.trim() ? `?q=${encodeURIComponent(q.trim())}` : ""
    return request<SupplierLibraryItem[]>(`/library/supplier${qs}`)
  },
  upsertSupplier: (data: {
    name: string
    supplier_name?: string
    unit: string
    price: number
    source?: string
  }) =>
    request<SupplierLibraryItem>("/library/supplier", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  updateSupplier: (id: string, data: { supplier_name?: string; unit?: string; price?: number }) =>
    request<SupplierLibraryItem>(`/library/supplier/${encodeURIComponent(id)}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  deleteSupplier: (id: string) =>
    request<void>(`/library/supplier/${encodeURIComponent(id)}`, { method: "DELETE" }),
}
