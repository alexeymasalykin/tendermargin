"use client"
import { useEffect, useState } from "react"
import { AlertTriangle, ChevronDown, ChevronUp } from "lucide-react"
import { cn, formatMoney } from "@/lib/utils"
import type { SmetaAnomaliesResponse } from "@/types/api"

export function SmetaAnomaliesBanner({ data }: { data: SmetaAnomaliesResponse | null }) {
  const [open, setOpen] = useState(() => Boolean(data && (data.high > 0 || data.total <= 5)))

  useEffect(() => {
    if (data && (data.high > 0 || data.total <= 5)) {
      setOpen(true)
    }
  }, [data])

  if (!data || data.total === 0) return null

  const hasHigh = data.high > 0

  return (
    <section
      className={cn(
        "rounded-lg border",
        hasHigh
          ? "border-destructive/40 bg-destructive/5"
          : "border-warning/40 bg-warning/5"
      )}
    >
      <button
        type="button"
        onClick={() => setOpen(v => !v)}
        className="w-full flex items-center justify-between gap-3 px-4 py-3 text-left"
      >
        <div className="flex items-center gap-2.5 text-sm">
          <AlertTriangle
            className={cn(
              "w-4 h-4 shrink-0",
              hasHigh ? "text-destructive" : "text-warning"
            )}
          />
          <span className="font-semibold text-foreground">
            Обнаружены возможные аномалии в смете: {data.total}
          </span>
          {data.high > 0 && (
            <span className="px-1.5 py-0.5 rounded bg-destructive/15 text-destructive text-xs font-medium">
              Критичных: {data.high}
            </span>
          )}
        </div>
        {open ? (
          <ChevronUp className="w-4 h-4 text-muted-foreground shrink-0" />
        ) : (
          <ChevronDown className="w-4 h-4 text-muted-foreground shrink-0" />
        )}
      </button>

      {open && (
        <div className="px-4 pb-3 border-t border-border/50 divide-y divide-border/50 max-h-72 overflow-y-auto">
          {data.anomalies.map((a, idx) => (
            <div key={`${a.item_id}-${a.kind}-${idx}`} className="py-2.5 flex flex-col sm:flex-row sm:items-start justify-between gap-2 text-xs">
              <div className="space-y-0.5 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-muted-foreground">№{a.item_number}</span>
                  <span
                    className={cn(
                      "px-1.5 py-0.5 rounded text-[11px] font-medium",
                      a.severity === "high"
                        ? "bg-destructive/15 text-destructive"
                        : "bg-warning/15 text-warning"
                    )}
                  >
                    {a.title}
                  </span>
                  <span className="font-medium text-foreground truncate max-w-xl">
                    {a.item_name}
                  </span>
                </div>
                <p className="text-muted-foreground">{a.detail}</p>
              </div>
              <div className="font-mono tabular-nums text-right shrink-0 text-foreground">
                <div>
                  {a.quantity} {a.unit}
                </div>
                <div className="text-muted-foreground">{formatMoney(a.total_price)} ₽</div>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  )
}
