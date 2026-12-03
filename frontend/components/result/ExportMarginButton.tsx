"use client"

import { useState } from "react"
import { Button } from "@/components/ui/button"
import { Download, Loader2 } from "lucide-react"

export function ExportMarginButton({ projectId }: { projectId: string }) {
  const [loading, setLoading] = useState(false)

  async function handleExport() {
    setLoading(true)
    try {
      const res = await fetch(`/api/v1/projects/${projectId}/margin/export`, {
        method: "POST",
        credentials: "include",
      })
      if (!res.ok) throw new Error("Export failed")
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement("a")
      a.href = url
      a.download = `margin-${projectId}.xlsx`
      a.click()
      URL.revokeObjectURL(url)
    } catch {
      console.error("Export failed")
    } finally {
      setLoading(false)
    }
  }

  return (
    <Button
      size="sm"
      onClick={handleExport}
      disabled={loading}
      className="h-9 px-4 rounded-md bg-primary text-primary-foreground hover:bg-[#0F3F22] font-medium shadow-none"
    >
      {loading ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Download className="w-4 h-4 mr-2" />}
      Экспорт в Excel
    </Button>
  )
}
