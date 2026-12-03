"use client"
import { useEffect, useState } from "react"
import { CheckCircle2, AlertCircle, HelpCircle, Check, X, AlertTriangle } from "lucide-react"
import { api } from "@/lib/api"
import { cn } from "@/lib/utils"
import { toast } from "sonner"
import type { PricelistMatch } from "@/types/api"

const CONF_COLOR = (c: number | null) =>
  c == null ? "text-muted-foreground" : c >= 0.85 ? "text-success" : c >= 0.5 ? "text-warning" : "text-destructive"
const CONF_ICON = (c: number | null) =>
  c != null && c >= 0.85 ? CheckCircle2 : c != null && c >= 0.5 ? HelpCircle : AlertCircle

const STATUS_LABEL: Record<PricelistMatch["status"], { text: string; cls: string }> = {
  accepted: { text: "Подтверждено", cls: "bg-success/10 text-success" },
  manual: { text: "Вручную", cls: "bg-primary/10 text-primary" },
  pending: { text: "Проверить", cls: "bg-warning/10 text-warning" },
  rejected: { text: "Очищено", cls: "bg-muted text-muted-foreground" },
}

export function MappingTable({ projectId, initial }: { projectId: string; initial: PricelistMatch[] }) {
  const [matches, setMatches] = useState(initial)
  const [drafts, setDrafts] = useState<Record<string, string>>(() =>
    Object.fromEntries(initial.map(m => [m.id, m.supplier_price != null ? String(m.supplier_price) : ""]))
  )

  useEffect(() => {
    setMatches(initial)
    setDrafts(
      Object.fromEntries(initial.map(m => [m.id, m.supplier_price != null ? String(m.supplier_price) : ""]))
    )
  }, [initial])

  async function handlePriceSave(id: string, rawValue: string) {
    const trimmed = rawValue.trim()
    const current = matches.find(m => m.id === id)
    if (!current) return

    if (trimmed === "") {
      if (current.supplier_price !== null) {
        await handleClear(id)
      }
      return
    }

    const v = parseFloat(trimmed.replace(",", "."))
    if (isNaN(v) || v < 0) return
    if (current.supplier_price === v) return

    try {
      const [updated] = await api.pricelist.updateMatches(projectId, [
        { id, supplier_price: v, status: "manual" },
      ])
      setMatches(prev => prev.map(m => m.id === id ? { ...m, ...updated } : m))
      setDrafts(prev => ({ ...prev, [id]: String(v) }))
      toast.success("Сохранено", { duration: 1500 })
    } catch {
      toast.error("Ошибка сохранения")
    }
  }

  async function handleAccept(id: string) {
    try {
      const [updated] = await api.pricelist.updateMatches(projectId, [
        { id, status: "accepted" },
      ])
      setMatches(prev => prev.map(m => m.id === id ? { ...m, ...updated } : m))
      toast.success("Подтверждено", { duration: 1500 })
    } catch {
      toast.error("Ошибка подтверждения")
    }
  }

  async function handleClear(id: string) {
    try {
      const [updated] = await api.pricelist.updateMatches(projectId, [
        { id, status: "rejected", clear_price: true },
      ])
      setMatches(prev => prev.map(m => m.id === id ? { ...m, ...updated } : m))
      setDrafts(prev => ({ ...prev, [id]: "" }))
      toast.success("Цена очищена", { duration: 1500 })
    } catch {
      toast.error("Ошибка очистки")
    }
  }

  async function handleSelect(id: string, materialId: string) {
    try {
      const updated = await api.pricelist.selectMatch(projectId, id)
      setMatches(prev =>
        prev.map(m =>
          m.material_id === materialId
            ? m.id === id
              ? { ...m, ...updated, is_selected: true }
              : { ...m, is_selected: false }
            : m
        )
      )
      toast.success("Поставщик выбран для расчёта", { duration: 1500 })
    } catch {
      toast.error("Ошибка выбора поставщика")
    }
  }

  const countByMaterial = matches.reduce<Record<string, number>>((acc, m) => {
    acc[m.material_id] = (acc[m.material_id] ?? 0) + 1
    return acc
  }, {})
  const hasMultipleSuppliers = Object.values(countByMaterial).some(c => c > 1)

  return (
    <div className="border border-border rounded-lg overflow-x-auto bg-surface">
      <table className="w-full text-sm">
        <thead className="bg-muted/50">
          <tr>
            <th className="px-4 py-3 text-left font-medium text-muted-foreground">Материал</th>
            {hasMultipleSuppliers && (
              <th className="px-4 py-3 text-left font-medium text-muted-foreground">Поставщик</th>
            )}
            <th className="px-4 py-3 text-left font-medium text-muted-foreground">Найдено в прайсе</th>
            <th className="px-4 py-3 text-center font-medium text-muted-foreground">Совпадение</th>
            <th className="px-4 py-3 text-center font-medium text-muted-foreground">Статус</th>
            <th className="px-4 py-3 text-right font-medium text-muted-foreground">Цена без НДС, ₽</th>
            <th className="px-4 py-3 text-right font-medium text-muted-foreground">Действия</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {matches.map(m => {
            const Icon = CONF_ICON(m.confidence)
            const st = STATUS_LABEL[m.status] ?? STATUS_LABEL.pending
            const isAlt = (countByMaterial[m.material_id] ?? 1) > 1 && m.is_selected === false
            return (
              <tr
                key={m.id}
                className={cn(
                  "hover:bg-muted/20",
                  isAlt && "opacity-70 bg-muted/10"
                )}
              >
                <td className="px-4 py-3 font-medium text-sm">
                  <div>{m.material_name}</div>
                  {m.material_unit && (
                    <span className="text-xs text-muted-foreground font-normal">{m.material_unit}</span>
                  )}
                </td>
                {hasMultipleSuppliers && (
                  <td className="px-4 py-3 text-xs">
                    <div className="flex items-center gap-1.5">
                      <span className="font-medium text-foreground">{m.supplier_label || "—"}</span>
                      {m.is_selected && (
                        <span className="px-1.5 py-0.5 rounded bg-primary/10 text-primary text-[11px] font-medium">
                          Выбран
                        </span>
                      )}
                    </div>
                  </td>
                )}
                <td className="px-4 py-3 text-muted-foreground">
                  <div className="flex items-center gap-2">
                    <span>{m.supplier_name ?? "—"}</span>
                    {m.unit_mismatch && (
                      <span
                        title="Единица измерения в прайсе отличается от сметной — проверьте цену"
                        className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-warning/15 text-warning text-xs font-medium shrink-0"
                      >
                        <AlertTriangle className="w-3 h-3" />
                        Ед. изм.!
                      </span>
                    )}
                  </div>
                </td>
                <td className="px-4 py-3">
                  <span className={cn("flex items-center justify-center gap-1 font-mono text-xs", CONF_COLOR(m.confidence))}>
                    <Icon className="w-3.5 h-3.5" />
                    {m.confidence != null ? (m.confidence * 100).toFixed(0) + "%" : "—"}
                  </span>
                </td>
                <td className="px-4 py-3 text-center">
                  <span className={cn("inline-block px-2 py-0.5 rounded text-xs font-medium", st.cls)}>
                    {st.text}
                  </span>
                </td>
                <td className="px-4 py-3 text-right">
                  <input
                    type="number"
                    min={0}
                    step="any"
                    value={drafts[m.id] ?? ""}
                    placeholder="Введите цену"
                    onChange={e => setDrafts(prev => ({ ...prev, [m.id]: e.target.value }))}
                    onBlur={e => handlePriceSave(m.id, e.target.value)}
                    onKeyDown={e => {
                      if (e.key === "Enter") {
                        (e.target as HTMLInputElement).blur()
                      }
                    }}
                    className="w-28 px-2 py-1 text-right font-mono tabular-nums text-sm rounded border border-border focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary bg-background"
                  />
                </td>
                <td className="px-4 py-3 text-right">
                  <div className="inline-flex items-center gap-1">
                    {isAlt && m.supplier_price != null && m.status !== "rejected" && (
                      <button
                        type="button"
                        onClick={() => handleSelect(m.id, m.material_id)}
                        className="px-2 py-1 rounded border border-border text-xs font-medium hover:border-primary hover:text-primary transition-colors"
                      >
                        Выбрать
                      </button>
                    )}
                    {m.status === "pending" && m.supplier_price != null && (
                      <button
                        type="button"
                        onClick={() => handleAccept(m.id)}
                        title="Подтвердить цену"
                        className="p-1.5 rounded hover:bg-success/10 text-success"
                      >
                        <Check className="w-4 h-4" />
                      </button>
                    )}
                    {(m.supplier_price != null || m.status !== "rejected") && (
                      <button
                        type="button"
                        onClick={() => handleClear(m.id)}
                        title="Очистить цену"
                        className="p-1.5 rounded hover:bg-destructive/10 text-muted-foreground hover:text-destructive"
                      >
                        <X className="w-4 h-4" />
                      </button>
                    )}
                  </div>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
