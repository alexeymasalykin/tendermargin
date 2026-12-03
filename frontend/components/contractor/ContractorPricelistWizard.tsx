"use client"
import { useEffect, useRef, useState } from "react"
import { useRouter } from "next/navigation"
import { Upload, Download, Loader2, ChevronDown, ChevronUp, AlertTriangle } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Progress } from "@/components/ui/progress"
import { api } from "@/lib/api"
import type { ContractorMapMatchPartial } from "@/lib/api/contractor"
import { cn } from "@/lib/utils"
import type { PricelistStructure } from "@/types/api"

type Step = "upload" | "detect" | "done"

export function ContractorPricelistWizard({ projectId }: { projectId: string }) {
  const router = useRouter()
  const [open, setOpen] = useState(false)
  const [step, setStep] = useState<Step>("upload")
  const [downloadingRfq, setDownloadingRfq] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [detecting, setDetecting] = useState(false)
  const [mapping, setMapping] = useState(false)
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [structure, setStructure] = useState<PricelistStructure | null>(null)
  const [rfqImported, setRfqImported] = useState<number | null>(null)
  const [summary, setSummary] = useState<{
    total: number
    filled: number
    mismatchCount: number
  } | null>(null)

  const pollTimerRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const pollGenRef = useRef(0)

  function stopPolling() {
    pollGenRef.current += 1
    if (pollTimerRef.current) {
      clearInterval(pollTimerRef.current)
      pollTimerRef.current = null
    }
  }

  useEffect(() => {
    return () => stopPolling()
  }, [])

  async function handleDownloadRfq() {
    setDownloadingRfq(true)
    setError(null)
    try {
      const res = await fetch(
        `/api/v1/projects/${encodeURIComponent(projectId)}/contractor-prices/export-rfq`,
        { method: "POST", credentials: "include" }
      )
      if (!res.ok) throw new Error("Export failed")
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement("a")
      a.href = url
      a.download = `rfq-works-${projectId}.xlsx`
      a.click()
      URL.revokeObjectURL(url)
    } catch {
      setError("Не удалось скачать ведомость работ")
    } finally {
      setDownloadingRfq(false)
    }
  }

  async function handleFile(file: File) {
    stopPolling()
    setUploading(true)
    setError(null)
    setSummary(null)
    setRfqImported(null)
    try {
      const uploaded = await api.contractor.uploadPricelist(projectId, file)
      if (uploaded.is_rfq_template) {
        setUploading(false)
        setRfqImported(uploaded.imported_count ?? 0)
        setStep("done")
        router.refresh()
        return
      }
      setStep("detect")
      setUploading(false)
      setDetecting(true)
      const s = await api.contractor.detectStructure(projectId)
      setStructure(s)
      setDetecting(false)
    } catch (e: unknown) {
      const detail = (e as { detail?: string })?.detail
      setError(detail ?? "Ошибка загрузки прайса подрядчика")
      setUploading(false)
      setDetecting(false)
    }
  }

  async function handleMap() {
    if (!structure) return
    stopPolling()
    setMapping(true)
    setError(null)
    setProgress(null)
    const gen = pollGenRef.current

    try {
      const payload: PricelistStructure = {
        header_row: Math.max(0, structure.header_row),
        name_col: Math.max(0, structure.name_col),
        price_col: Math.max(0, structure.price_col),
        unit_col: structure.unit_col !== null ? Math.max(0, structure.unit_col) : null,
        vat_included: structure.vat_included,
        vat_rate: Math.max(0, structure.vat_rate),
      }
      const { task_id: tid } = await api.contractor.mapPricelist(projectId, payload)

      pollTimerRef.current = setInterval(async () => {
        if (pollGenRef.current !== gen) return
        try {
          const s = await api.contractor.mapStatus(projectId, tid)
          if (pollGenRef.current !== gen) return
          setProgress({ done: s.progress, total: s.total })
          if (s.status === "completed") {
            stopPolling()
            setMapping(false)
            setStep("done")
            const matches: ContractorMapMatchPartial[] = s.matches ?? []
            const filled = matches.filter(
              m => m.supplier_price != null && (m.confidence ?? 0) >= 0.5 && !m.unit_mismatch
            ).length
            const mismatchCount = matches.filter(m => m.unit_mismatch).length
            setSummary({ total: s.total, filled, mismatchCount })
            router.refresh()
          } else if (s.status === "failed") {
            stopPolling()
            setMapping(false)
            setError(s.error || "Ошибка маппинга расценок")
          }
        } catch {
          if (pollGenRef.current !== gen) return
          stopPolling()
          setMapping(false)
          setError("Ошибка получения статуса")
        }
      }, 2000)
    } catch (e: unknown) {
      const detail = (e as { detail?: string })?.detail
      setError(detail ?? "Ошибка запуска маппинга")
      setMapping(false)
    }
  }

  const previewRows = (structure?.preview_rows ?? []).slice(0, 8)
  const previewCols = previewRows.reduce((max, r) => Math.max(max, Math.min(r.length, 8)), 0)

  return (
    <div className="border border-border rounded-lg bg-surface">
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5">
        <button
          type="button"
          onClick={() => setOpen(v => !v)}
          className="flex items-center gap-2 text-sm font-medium text-left hover:text-primary transition-colors"
        >
          <Upload className="w-4 h-4 text-muted-foreground" />
          <span>Загрузить заполненную ведомость работ или прайс подрядчика</span>
          {open ? (
            <ChevronUp className="w-4 h-4 text-muted-foreground" />
          ) : (
            <ChevronDown className="w-4 h-4 text-muted-foreground" />
          )}
        </button>

        <Button
          variant="outline"
          size="sm"
          onClick={handleDownloadRfq}
          disabled={downloadingRfq}
        >
          {downloadingRfq ? (
            <Loader2 className="w-3.5 h-3.5 mr-1.5 animate-spin" />
          ) : (
            <Download className="w-3.5 h-3.5 mr-1.5" />
          )}
          Скачать ведомость работ (.xlsx)
        </Button>
      </div>

      {open && (
        <div className="px-4 pb-4 pt-1 border-t border-border space-y-4">
          {step === "upload" && (
            <label className={cn(
              "flex flex-col items-center justify-center border-2 border-dashed rounded-lg p-8 cursor-pointer transition-colors",
              "border-border hover:border-primary/50"
            )}>
              <Upload className="w-6 h-6 text-muted-foreground mb-2" />
              <p className="text-sm font-medium">Выберите заполненную ведомость работ или прайс подрядчика (.xlsx, .xls, .pdf)</p>
              <p className="text-xs text-muted-foreground mt-1">
                Заполненная ведомость из TenderMargin импортируется мгновенно без AI; сторонний прайс — через авто-маппинг
              </p>
              <input
                type="file"
                accept=".xlsx,.xls,.pdf"
                className="sr-only"
                onChange={e => {
                  const f = e.target.files?.[0]
                  e.target.value = ""
                  if (f) handleFile(f)
                }}
                disabled={uploading}
              />
              {uploading && <p className="text-xs text-muted-foreground mt-2">Загрузка...</p>}
            </label>
          )}

          {step === "detect" && (
            <div className="space-y-4">
              {detecting && <p className="text-sm text-muted-foreground">Анализ структуры прайса...</p>}
              {!detecting && !structure && (
                <Button
                  variant="outline"
                  onClick={() => { stopPolling(); setStep("upload"); setError(null) }}
                >
                  Вернуться к загрузке
                </Button>
              )}
              {structure && !detecting && (
                <>
                  <div className="bg-muted/40 border rounded-lg p-4 space-y-3">
                    <div className="flex items-center justify-between">
                      <p className="text-sm font-medium">Структура прайса подрядчика</p>
                      <button
                        type="button"
                        onClick={() => { stopPolling(); setStep("upload"); setStructure(null) }}
                        className="text-xs text-muted-foreground hover:text-foreground underline"
                        disabled={mapping}
                      >
                        Другой файл
                      </button>
                    </div>

                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                      <label className="space-y-1 text-xs">
                        <span className="text-muted-foreground">Строка заголовка (№)</span>
                        <input
                          type="number"
                          min={1}
                          value={structure.header_row + 1}
                          onChange={e => {
                            const v = Math.max(1, parseInt(e.target.value || "1", 10))
                            setStructure({ ...structure, header_row: v - 1 })
                          }}
                          disabled={mapping}
                          className="w-full px-2.5 py-1.5 rounded border border-border bg-background font-mono text-sm"
                        />
                      </label>

                      <label className="space-y-1 text-xs">
                        <span className="text-muted-foreground">Колонка работ (№)</span>
                        <input
                          type="number"
                          min={1}
                          value={structure.name_col + 1}
                          onChange={e => {
                            const v = Math.max(1, parseInt(e.target.value || "1", 10))
                            setStructure({ ...structure, name_col: v - 1 })
                          }}
                          disabled={mapping}
                          className="w-full px-2.5 py-1.5 rounded border border-border bg-background font-mono text-sm"
                        />
                      </label>

                      <label className="space-y-1 text-xs">
                        <span className="text-muted-foreground">Колонка цены (№)</span>
                        <input
                          type="number"
                          min={1}
                          value={structure.price_col + 1}
                          onChange={e => {
                            const v = Math.max(1, parseInt(e.target.value || "1", 10))
                            setStructure({ ...structure, price_col: v - 1 })
                          }}
                          disabled={mapping}
                          className="w-full px-2.5 py-1.5 rounded border border-border bg-background font-mono text-sm"
                        />
                      </label>

                      <label className="space-y-1 text-xs">
                        <span className="text-muted-foreground">Колонка ед. изм. (опц.)</span>
                        <input
                          type="number"
                          min={1}
                          placeholder="нет"
                          value={structure.unit_col !== null ? structure.unit_col + 1 : ""}
                          onChange={e => {
                            const raw = e.target.value.trim()
                            setStructure({
                              ...structure,
                              unit_col: raw === "" ? null : Math.max(0, parseInt(raw, 10) - 1),
                            })
                          }}
                          disabled={mapping}
                          className="w-full px-2.5 py-1.5 rounded border border-border bg-background font-mono text-sm"
                        />
                      </label>

                      <label className="flex items-center gap-2 text-xs pt-5 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={structure.vat_included}
                          onChange={e => setStructure({ ...structure, vat_included: e.target.checked })}
                          disabled={mapping}
                          className="rounded border-border"
                        />
                        <span>Цены с НДС (вычесть)</span>
                      </label>

                      <label className="space-y-1 text-xs">
                        <span className="text-muted-foreground">Ставка НДС, %</span>
                        <input
                          type="number"
                          min={0}
                          max={100}
                          step={1}
                          value={structure.vat_rate}
                          onChange={e => {
                            const v = Math.max(0, Math.min(100, parseFloat(e.target.value || "0")))
                            setStructure({ ...structure, vat_rate: isNaN(v) ? 0 : v })
                          }}
                          disabled={mapping || !structure.vat_included}
                          className="w-full px-2.5 py-1.5 rounded border border-border bg-background font-mono text-sm disabled:opacity-50"
                        />
                      </label>
                    </div>

                    {previewRows.length > 0 && previewCols > 0 && (
                      <div className="overflow-x-auto border border-border rounded bg-background">
                        <table className="w-full text-xs">
                          <thead className="bg-muted/60">
                            <tr>
                              <th className="px-2 py-1 text-left font-mono text-muted-foreground w-10">#</th>
                              {Array.from({ length: previewCols }, (_, cIdx) => {
                                const tag =
                                  cIdx === structure.name_col ? "Работа"
                                  : cIdx === structure.price_col ? "Цена"
                                  : cIdx === structure.unit_col ? "Ед."
                                  : null
                                return (
                                  <th key={cIdx} className="px-2 py-1 text-left font-mono text-muted-foreground">
                                    Кол. {cIdx + 1}
                                    {tag && (
                                      <span className="ml-1 px-1 py-0.5 rounded bg-primary/15 text-primary font-sans">
                                        {tag}
                                      </span>
                                    )}
                                  </th>
                                )
                              })}
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-border">
                            {previewRows.map((row, rIdx) => (
                              <tr
                                key={rIdx}
                                className={cn(rIdx === structure.header_row && "bg-primary/10 font-medium")}
                              >
                                <td className="px-2 py-1 font-mono text-muted-foreground">{rIdx + 1}</td>
                                {Array.from({ length: previewCols }, (_, cIdx) => (
                                  <td key={cIdx} className="px-2 py-1 max-w-[180px] truncate">
                                    {row[cIdx] ?? ""}
                                  </td>
                                ))}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>

                  <Button onClick={handleMap} disabled={mapping}>
                    {mapping ? "Сопоставление работ..." : "Сопоставить и заполнить цены"}
                  </Button>
                </>
              )}

              {mapping && progress && (
                <div className="space-y-1">
                  <p className="text-xs text-muted-foreground">Обработано: {progress.done}/{progress.total}</p>
                  <Progress
                    value={progress.total > 0 ? (progress.done / progress.total) * 100 : 0}
                    className="h-2"
                  />
                </div>
              )}
            </div>
          )}

          {step === "done" && (summary || rfqImported !== null) && (
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <p className="text-sm text-success">
                  {rfqImported !== null
                    ? `✓ Распознана ведомость работ: мгновенно импортировано ${rfqImported} расценок (без AI). Таблица ниже обновлена.`
                    : `✓ Заполнено расценок: ${summary!.filled} из ${summary!.total}. Таблица ниже обновлена.`}
                </p>
                <button
                  type="button"
                  onClick={() => {
                    setStep("upload")
                    setStructure(null)
                    setSummary(null)
                    setRfqImported(null)
                  }}
                  className="text-xs text-muted-foreground hover:text-foreground underline"
                >
                  Загрузить другой файл
                </button>
              </div>
              {summary && summary.mismatchCount > 0 && (
                <p className="flex items-center gap-1.5 text-xs text-warning">
                  <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                  По {summary.mismatchCount} поз. не совпали единицы измерения (например, 100 м² vs м²) — цены не подставлены, введите их вручную.
                </p>
              )}
            </div>
          )}
        </div>
      )}

      {error && (
        <p className="px-4 pb-3 text-sm text-destructive">{error}</p>
      )}
    </div>
  )
}
