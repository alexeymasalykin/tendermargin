import { cookies } from "next/headers"
import { MarginChart } from "@/components/result/MarginChart"
import { ResultTable } from "@/components/result/ResultTable"
import { ExportMarginButton } from "@/components/result/ExportMarginButton"
import { AuctionSimulator } from "@/components/result/AuctionSimulator"
import { formatMoney, formatPercent, cn } from "@/lib/utils"
import type { MarginResult } from "@/types/api"
import { INTERNAL_API_URL } from "@/lib/api/server"

async function getMargin(projectId: string): Promise<MarginResult | null> {
  const cookieStore = await cookies()
  const token = cookieStore.get("access_token")
  const res = await fetch(`${INTERNAL_API_URL}/api/v1/projects/${projectId}/margin`, {
    headers: { Cookie: `access_token=${token?.value}` },
    cache: "no-store",
  })
  if (!res.ok) return null
  return res.json()
}

function formatCompactRub(value: number): string {
  const abs = Math.abs(value)
  if (abs >= 1_000_000) {
    return (value / 1_000_000).toLocaleString("ru-RU", { maximumFractionDigits: 1 }) + " млн ₽"
  }
  return formatMoney(value) + " ₽"
}

export default async function ResultPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  const margin = await getMargin(id)

  const ceiling = margin?.total_ceiling ?? 0
  const cost = margin?.total_cost ?? 0
  const totalMargin = margin?.total_margin ?? 0
  const costSharePct = ceiling > 0 ? Math.min(100, Math.max(0, (cost / ceiling) * 100)) : 0
  const marginSharePct = Math.max(0, 100 - costSharePct)

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-xl font-semibold tracking-tight text-foreground">
          Результат расчёта
        </h1>
        {margin && <ExportMarginButton projectId={id} />}
      </div>

      {!margin ? (
        <div className="rounded-lg border border-border bg-surface p-8 text-center">
          <p className="text-sm text-muted-foreground">
            Заполните расценки подрядчика или загрузите прайс поставщика для расчёта маржи.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            {/* Left summary panel */}
            <section className="lg:col-span-7 rounded-lg border border-border bg-surface p-5 flex flex-col justify-between gap-5">
              <div>
                <p className="text-xs font-medium text-muted-foreground">
                  Прогнозируемая маржа
                </p>
                <div className="mt-2 flex flex-wrap items-baseline gap-x-4 gap-y-1">
                  <span
                    className={cn(
                      "text-3xl sm:text-[34px] font-bold font-mono tabular-nums tracking-tight leading-none",
                      margin.margin_pct >= 0 ? "text-primary" : "text-destructive"
                    )}
                  >
                    {formatPercent(margin.margin_pct)}
                  </span>
                  <span className="hidden sm:inline-block h-6 w-px bg-border self-center" aria-hidden="true" />
                  <span className="text-2xl sm:text-[30px] font-bold font-mono tabular-nums tracking-tight text-foreground leading-none">
                    {totalMargin >= 0 ? "+" : ""}{formatMoney(totalMargin)} ₽
                  </span>
                </div>
              </div>

              {/* Cost vs Margin stacked bar */}
              <div className="space-y-2">
                <div className="flex items-center justify-between text-xs gap-4">
                  <span className="text-foreground font-medium">
                    Себестоимость{" "}
                    <span className="font-mono tabular-nums">{formatCompactRub(cost)}</span>
                  </span>
                  <span className="text-foreground font-medium">
                    Маржа{" "}
                    <span className="font-mono tabular-nums">{formatCompactRub(totalMargin)}</span>
                  </span>
                </div>
                <div className="h-5 w-full rounded-sm overflow-hidden flex gap-0.5 bg-muted">
                  <div
                    className="h-full bg-[#1C1F24] transition-all"
                    style={{ width: `${costSharePct}%` }}
                    title={`Себестоимость: ${formatMoney(cost)} ₽`}
                  />
                  {marginSharePct > 0 && (
                    <div
                      className="h-full bg-primary transition-all"
                      style={{ width: `${marginSharePct}%` }}
                      title={`Маржа: ${formatMoney(totalMargin)} ₽`}
                    />
                  )}
                </div>
              </div>

              {/* Inline secondary KPIs */}
              <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs sm:text-sm text-muted-foreground pt-1 border-t border-border/60">
                <span>
                  НМЦК <strong className="font-mono tabular-nums font-medium text-foreground">{formatCompactRub(ceiling)}</strong>
                </span>
                <span aria-hidden="true">·</span>
                <span>
                  Макс. снижение <strong className="font-mono tabular-nums font-medium text-foreground">{formatPercent(margin.max_discount_pct)}</strong>
                </span>
                <span aria-hidden="true">·</span>
                <span>
                  Цена пол <strong className="font-mono tabular-nums font-medium text-foreground">{formatCompactRub(margin.floor_price)}</strong>
                </span>
                <span aria-hidden="true">·</span>
                <span>
                  Покрытие <strong className="font-mono tabular-nums font-medium text-foreground">{margin.coverage_pct.toFixed(0)}%</strong>
                </span>
              </div>
            </section>

            {/* Right distribution histogram */}
            <section className="lg:col-span-5">
              <MarginChart items={margin.items} />
            </section>
          </div>

          <AuctionSimulator projectId={id} margin={margin} />

          <ResultTable items={margin.items} />
        </div>
      )}
    </div>
  )
}
