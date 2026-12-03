"use client"
import { useState, useCallback, useEffect, useRef } from "react"
import { useRouter } from "next/navigation"
import { Upload, FileSpreadsheet, Loader2 } from "lucide-react"
import { api } from "@/lib/api"
import { cn } from "@/lib/utils"

export const ITEM_TYPE_COLORS: Record<string, string> = {
  work: "border-l-primary",
  material: "border-l-success",
  equipment: "border-l-warning",
  mechanism: "border-l-muted-foreground",
}

const POLL_INTERVAL_MS = 1000
const MAX_POLL_ATTEMPTS = 120

export function SmetaUpload({
  projectId,
  initialStatus,
  initialError,
}: {
  projectId: string
  initialStatus?: "none" | "pending" | "processing" | "completed" | "failed"
  initialError?: string | null
}) {
  const router = useRouter()
  const [dragging, setDragging] = useState(false)
  const [phase, setPhase] = useState<"idle" | "uploading" | "parsing">(
    initialStatus === "pending" || initialStatus === "processing" ? "parsing" : "idle"
  )
  const [error, setError] = useState<string | null>(
    initialStatus === "failed" ? (initialError ?? "Ошибка при разборе файла сметы") : null
  )
  const pollGenRef = useRef(0)

  useEffect(() => {
    return () => {
      pollGenRef.current += 1
    }
  }, [])

  const pollUntilDone = useCallback(async () => {
    const gen = ++pollGenRef.current
    setPhase("parsing")
    for (let attempt = 0; attempt < MAX_POLL_ATTEMPTS; attempt++) {
      if (pollGenRef.current !== gen) return
      try {
        const st = await api.smeta.status(projectId)
        if (pollGenRef.current !== gen) return
        if (st.status === "completed") {
          setPhase("idle")
          router.refresh()
          return
        }
        if (st.status === "failed") {
          setPhase("idle")
          setError(st.error ?? "Ошибка при разборе файла сметы")
          return
        }
        if (st.status === "none") {
          setPhase("idle")
          return
        }
      } catch (e: any) {
        if (pollGenRef.current !== gen) return
        setPhase("idle")
        setError(e?.detail ?? "Не удалось получить статус разбора сметы")
        return
      }
      await new Promise((resolve) => setTimeout(resolve, POLL_INTERVAL_MS))
    }
    if (pollGenRef.current === gen) {
      setPhase("idle")
      setError("Превышено время ожидания разбора сметы. Обновите страницу через минуту.")
    }
  }, [projectId, router])

  useEffect(() => {
    if (initialStatus === "pending" || initialStatus === "processing") {
      void pollUntilDone()
    }
  }, [initialStatus, pollUntilDone])

  const handleFile = useCallback(
    async (file: File) => {
      const ext = file.name.split(".").pop()?.toLowerCase()
      if (!["xlsx", "xls"].includes(ext ?? "")) {
        setError("Поддерживаются только Excel-файлы (.xlsx, .xls)")
        return
      }
      setPhase("uploading")
      setError(null)
      try {
        await api.smeta.upload(projectId, file)
        await pollUntilDone()
      } catch (e: any) {
        setPhase("idle")
        setError(e?.detail ?? "Ошибка загрузки")
      }
    },
    [projectId, pollUntilDone]
  )

  const onDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault()
      setDragging(false)
      const file = e.dataTransfer.files[0]
      if (file) void handleFile(file)
    },
    [handleFile]
  )

  const busy = phase !== "idle"

  return (
    <div>
      <label
        htmlFor="smeta-upload"
        onDragOver={(e) => {
          e.preventDefault()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={cn(
          "flex flex-col items-center justify-center border-2 border-dashed rounded-lg p-12 cursor-pointer transition-colors",
          dragging ? "border-primary bg-primary/5" : "border-border hover:border-primary/50",
          busy && "opacity-60 pointer-events-none"
        )}
      >
        {busy ? (
          <Loader2 className="w-8 h-8 text-primary animate-spin mb-3" />
        ) : (
          <Upload className="w-8 h-8 text-muted-foreground mb-3" />
        )}
        <p className="text-sm font-medium">
          {phase === "uploading"
            ? "Загрузка файла..."
            : phase === "parsing"
            ? "Разбор сметы..."
            : "Перетащите смету или нажмите"}
        </p>
        <p className="text-xs text-muted-foreground mt-1">ГРАНД-Смета Excel до 200 МБ</p>
        <div className="flex items-center gap-2 mt-4">
          <FileSpreadsheet className="w-4 h-4 text-success" />
          <span className="text-xs text-muted-foreground">.xlsx / .xls</span>
        </div>
      </label>
      <input
        id="smeta-upload"
        type="file"
        accept=".xlsx,.xls"
        className="sr-only"
        onChange={(e) => {
          const f = e.target.files?.[0]
          if (f) void handleFile(f)
          e.target.value = ""
        }}
        disabled={busy}
      />
      {error && <p className="text-sm text-destructive mt-2">{error}</p>}
    </div>
  )
}
