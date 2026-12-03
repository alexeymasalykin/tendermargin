"use client"
import { useEffect, useState } from "react"
import { useRouter } from "next/navigation"
import { SlidersHorizontal, TrendingDown } from "lucide-react"
import { Button } from "@/components/ui/button"
import { api } from "@/lib/api"
import { cn, formatMoney, formatPercent } from "@/lib/utils"
import { toast } from "sonner"
import type { MarginResult, TaxRegime } from "@/types/api"

const REGIME_OPTIONS: { value: TaxRegime; label: string; defaultRate: number }[] = [
  { value: "osno", label: "ОСНО (без налога с оборота)", defaultRate: 0 },
  { value: "usn_income", label: "УСН Доходы", defaultRate: 6 },
  { value: "usn_profit", label: "УСН Доходы − Расходы", defaultRate: 15 },
]

function computeSimulatedTax(
  revenue: number,
  baseCost: number,
  regime: TaxRegime,
  ratePct: number
): number {
  if (revenue <= 0 || ratePct <= 0 || regime === "osno") return 0
  const rate = ratePct / 100
  if (regime === "usn_income") return revenue * rate
  if (regime === "usn_profit") {
    const taxable = Math.max(0, revenue - baseCost)
    return Math.max(taxable * rate, revenue * 0.01)
  }
  return 0
}

export function AuctionSimulator({
  projectId,
  margin,
}: {
  projectId: string
  margin: MarginResult
}) {
  const router = useRouter()
  const [showSettings, setShowSettings] = useState(false)
  const [saving, setSaving] = useState(false)

  // Editable project economics state
  const [targetMarginPct, setTargetMarginPct] = useState(margin.target_margin_pct)
  const [taxRegime, setTaxRegime] = useState<TaxRegime>(margin.tax_regime)
  const [taxRatePct, setTaxRatePct] = useState(margin.tax_rate_pct)
  const [overheadPct, setOverheadPct] = useState(margin.overhead_pct)
  const [extraCosts, setExtraCosts] = useState(margin.extra_costs)

  // Interactive auction discount slider (%)
  const [discountPct, setDiscountPct] = useState(0)

  useEffect(() => {
    setTargetMarginPct(margin.target_margin_pct)
    setTaxRegime(margin.tax_regime)
    setTaxRatePct(margin.tax_rate_pct)
    setOverheadPct(margin.overhead_pct)
    setExtraCosts(margin.extra_costs)
  }, [
    margin.target_margin_pct,
    margin.tax_regime,
    margin.tax_rate_pct,
    margin.overhead_pct,
    margin.extra_costs,
  ])

  const maxSlider = Math.min(
    50,
    Math.max(25, Math.ceil(Math.max(0, margin.max_discount_pct)) + 10)
  )

  const contractPrice = margin.total_ceiling * (1 - discountPct / 100)
  const baseCost = margin.direct_cost + margin.overhead_cost
  const simTax = computeSimulatedTax(
    contractPrice,
    baseCost,
    margin.tax_regime,
    margin.tax_rate_pct
  )
  const simProfit = contractPrice - baseCost - simTax
  const simMarginPct = contractPrice > 0 ? (simProfit / contractPrice) * 100 : 0

  const statusTone =
    simProfit < 0
      ? { label: "Убыток", cls: "bg-destructive/10 text-destructive" }
      : simProfit < margin.min_profit
      ? { label: "Ниже целевой прибыли", cls: "bg-warning/15 text-warning" }
      : { label: "Выше целевой прибыли", cls: "bg-success/10 text-success" }

  function handleRegimeChange(next: TaxRegime) {
    setTaxRegime(next)
    const opt = REGIME_OPTIONS.find(o => o.value === next)
    if (opt) setTaxRatePct(opt.defaultRate)
  }

  async function handleSaveEconomics() {
    setSaving(true)
    try {
      await api.projects.update(projectId, {
        target_margin_pct: Math.max(0, Math.min(90, targetMarginPct)),
        tax_regime: taxRegime,
        tax_rate_pct: taxRegime === "osno" ? 0 : Math.max(0, Math.min(50, taxRatePct)),
        overhead_pct: Math.max(0, Math.min(50, overheadPct)),
        extra_costs: Math.max(0, extraCosts),
      })
      toast.success("Параметры экономики сохранены")
      router.refresh()
    } catch {
      toast.error("Не удалось сохранить параметры")
    } finally {
      setSaving(false)
    }
  }

  const maxDiscountClamped = Math.max(0, Math.min(maxSlider, Math.floor(margin.max_discount_pct * 2) / 2))

  return (
    <section className="rounded-lg border border-border bg-surface p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <TrendingDown className="w-4 h-4 text-muted-foreground" />
          <h2 className="text-sm font-semibold text-foreground">Симулятор торгов и экономика</h2>
          <span className={cn("px-2 py-0.5 rounded text-xs font-medium", statusTone.cls)}>
            {statusTone.label}
          </span>
        </div>

        <button
          type="button"
          onClick={() => setShowSettings(v => !v)}
          className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground transition-colors"
        >
          <SlidersHorizontal className="w-3.5 h-3.5" />
          <span>{showSettings ? "Скрыть параметры" : "Налоги и накладные"}</span>
        </button>
      </div>

      {/* Interactive discount slider */}
      <div className="space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <span className="text-muted-foreground">
            Снижение на аукционе:{" "}
            <strong className="font-mono tabular-nums text-foreground text-sm">
              −{discountPct.toFixed(1)}%
            </strong>
          </span>
          <div className="flex items-center gap-1.5">
            {[0, 5, 10].map(preset => (
              <button
                key={preset}
                type="button"
                onClick={() => setDiscountPct(preset)}
                className={cn(
                  "px-2 py-0.5 rounded border text-xs font-mono transition-colors",
                  Math.abs(discountPct - preset) < 0.01
                    ? "border-primary bg-primary/10 text-primary"
                    : "border-border text-muted-foreground hover:text-foreground"
                )}
              >
                {preset}%
              </button>
            ))}
            {margin.max_discount_pct > 0 && (
              <button
                type="button"
                onClick={() => setDiscountPct(maxDiscountClamped)}
                className={cn(
                  "px-2 py-0.5 rounded border text-xs font-mono transition-colors",
                  Math.abs(discountPct - maxDiscountClamped) < 0.01
                    ? "border-primary bg-primary/10 text-primary"
                    : "border-border text-muted-foreground hover:text-foreground"
                )}
              >
                Макс. ({margin.max_discount_pct.toFixed(1)}%)
              </button>
            )}
          </div>
        </div>

        <input
          type="range"
          min={0}
          max={maxSlider}
          step={0.5}
          value={discountPct}
          onChange={e => setDiscountPct(parseFloat(e.target.value))}
          aria-label="Снижение НМЦК на аукционе, %"
          className="w-full accent-primary cursor-pointer"
        />

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1">
          <div className="rounded border border-border/70 bg-background px-3 py-2">
            <p className="text-[11px] text-muted-foreground">Цена контракта</p>
            <p className="font-mono tabular-nums text-sm font-semibold text-foreground mt-0.5">
              {formatMoney(contractPrice)} ₽
            </p>
          </div>
          <div className="rounded border border-border/70 bg-background px-3 py-2">
            <p className="text-[11px] text-muted-foreground">Чистая прибыль</p>
            <p
              className={cn(
                "font-mono tabular-nums text-sm font-semibold mt-0.5",
                simProfit >= 0 ? "text-foreground" : "text-destructive"
              )}
            >
              {simProfit >= 0 ? "+" : ""}
              {formatMoney(simProfit)} ₽
            </p>
          </div>
          <div className="rounded border border-border/70 bg-background px-3 py-2">
            <p className="text-[11px] text-muted-foreground">Рентабельность</p>
            <p
              className={cn(
                "font-mono tabular-nums text-sm font-semibold mt-0.5",
                simMarginPct >= margin.target_margin_pct
                  ? "text-success"
                  : simMarginPct >= 0
                  ? "text-warning"
                  : "text-destructive"
              )}
            >
              {formatPercent(simMarginPct)}
            </p>
          </div>
          <div className="rounded border border-border/70 bg-background px-3 py-2">
            <p className="text-[11px] text-muted-foreground">Налог + доп. расходы</p>
            <p className="font-mono tabular-nums text-sm font-medium text-muted-foreground mt-0.5">
              {formatMoney(simTax + margin.overhead_cost)} ₽
            </p>
          </div>
        </div>
      </div>

      {/* Collapsible project economics settings */}
      {showSettings && (
        <div className="pt-3 border-t border-border/70 space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            <label className="space-y-1 text-xs">
              <span className="text-muted-foreground">Целевая прибыль, %</span>
              <input
                type="number"
                min={0}
                max={90}
                step={0.5}
                value={targetMarginPct}
                onChange={e => setTargetMarginPct(parseFloat(e.target.value) || 0)}
                className="w-full px-2.5 py-1.5 rounded border border-border bg-background font-mono text-sm"
              />
            </label>

            <label className="space-y-1 text-xs">
              <span className="text-muted-foreground">Налоговый режим</span>
              <select
                value={taxRegime}
                onChange={e => handleRegimeChange(e.target.value as TaxRegime)}
                className="w-full px-2.5 py-1.5 rounded border border-border bg-background text-sm"
              >
                {REGIME_OPTIONS.map(o => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1 text-xs">
              <span className="text-muted-foreground">Ставка налога, %</span>
              <input
                type="number"
                min={0}
                max={50}
                step={0.5}
                value={taxRatePct}
                disabled={taxRegime === "osno"}
                onChange={e => setTaxRatePct(parseFloat(e.target.value) || 0)}
                className="w-full px-2.5 py-1.5 rounded border border-border bg-background font-mono text-sm disabled:opacity-50"
              />
            </label>

            <label className="space-y-1 text-xs">
              <span className="text-muted-foreground">Накладные, % НМЦК</span>
              <input
                type="number"
                min={0}
                max={50}
                step={0.5}
                value={overheadPct}
                onChange={e => setOverheadPct(parseFloat(e.target.value) || 0)}
                className="w-full px-2.5 py-1.5 rounded border border-border bg-background font-mono text-sm"
              />
            </label>

            <label className="space-y-1 text-xs">
              <span className="text-muted-foreground">Доп. расходы, ₽</span>
              <input
                type="number"
                min={0}
                step={1000}
                value={extraCosts}
                onChange={e => setExtraCosts(parseFloat(e.target.value) || 0)}
                className="w-full px-2.5 py-1.5 rounded border border-border bg-background font-mono text-sm"
              />
            </label>
          </div>

          <div className="flex justify-end">
            <Button size="sm" onClick={handleSaveEconomics} disabled={saving}>
              {saving ? "Сохранение..." : "Применить параметры"}
            </Button>
          </div>
        </div>
      )}
    </section>
  )
}
