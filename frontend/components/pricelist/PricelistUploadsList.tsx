"use client"
import { useState } from "react"
import { useRouter } from "next/navigation"
import { FileSpreadsheet, Trash2 } from "lucide-react"
import { api } from "@/lib/api"
import { toast } from "sonner"
import type { PricelistUpload } from "@/types/api"

export function PricelistUploadsList({
  projectId,
  uploads,
}: {
  projectId: string
  uploads: PricelistUpload[]
}) {
  const router = useRouter()
  const [deletingId, setDeletingId] = useState<string | null>(null)

  if (uploads.length === 0) return null

  async function handleDelete(uploadId: string) {
    setDeletingId(uploadId)
    try {
      await api.pricelist.deleteUpload(projectId, uploadId)
      toast.success("Прайс удалён")
      router.refresh()
    } catch {
      toast.error("Не удалось удалить прайс")
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <div className="space-y-2">
      <p className="text-xs font-medium text-muted-foreground">
        Загруженные прайсы поставщиков ({uploads.length})
      </p>
      <div className="flex flex-wrap gap-2">
        {uploads.map(u => (
          <div
            key={u.id}
            className="inline-flex items-center gap-2.5 rounded-lg border border-border bg-surface px-3 py-2 text-xs"
          >
            <FileSpreadsheet className="w-4 h-4 text-muted-foreground shrink-0" />
            <div>
              <div className="font-medium text-foreground">{u.supplier_label || u.filename}</div>
              <div className="text-[11px] text-muted-foreground">
                {u.filename} · {u.match_count} поз.
              </div>
            </div>
            <button
              type="button"
              onClick={() => handleDelete(u.id)}
              disabled={deletingId === u.id}
              title="Удалить прайс"
              className="p-1 rounded text-muted-foreground hover:text-destructive hover:bg-destructive/10 disabled:opacity-50"
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          </div>
        ))}
      </div>
    </div>
  )
}
