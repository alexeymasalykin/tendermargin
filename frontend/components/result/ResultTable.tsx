"use client"

import { useMemo, useState } from "react"
import { createColumnHelper } from "@tanstack/react-table"
import { DataTable } from "@/components/tables/DataTable"
import { formatMoney, formatPercent, cn } from "@/lib/utils"
import type { MarginItem, MarginStatus } from "@/types/api"

const STATUS_LABELS: Record<MarginStatus, string> = {
  green: "Норма",
  yellow: "Внимание",
  red: "Риск",
  loss: "Убыток",
}

const STATUS_DOT: Record<MarginStatus, string> = {
  green: "bg-success",
  yellow: "bg-warning",
  red: "bg-destructive",
  loss: "bg-destructive",
}

const STATUS_BAR: Record<MarginStatus, string> = {
  green: "bg-success",
  yellow: "bg-warning",
  red: "bg-destructive",
  loss: "bg-destructive",
}

const col = createColumnHelper<MarginItem>()

const columns = [
  col.display({
    id: "num",
    header: "№",
    cell: i => (
      <span className="font-mono tabular-nums text-xs text-muted-foreground">
        {i.row.index + 1}
      </span>
    ),
  }),
  col.accessor("name", {
    header: "Наименование",
    cell: i => <span className="text-foreground">{i.getValue()}</span>,
  }),
  col.accessor("unit", {
    header: "Ед.",
    cell: i => <span className="text-muted-foreground whitespace-nowrap">{i.getValue()}</span>,
  }),
  col.accessor("ceiling_price", {
    header: () => <span className="block text-right w-full">Потолок ₽</span>,
    cell: i => (
      <span className="font-mono tabular-nums text-right block text-muted-foreground whitespace-nowrap">
        {formatMoney(i.getValue())}
      </span>
    ),
  }),
  col.accessor("cost_price", {
    header: () => <span className="block text-right w-full">Себестоимость ₽</span>,
    cell: i => (
      <span className="font-mono tabular-nums text-right block text-foreground whitespace-nowrap">
        {formatMoney(i.getValue())}
      </span>
    ),
  }),
  col.accessor("margin_pct", {
    header: () => <span className="block text-right w-full">Маржа %</span>,
    cell: i => {
      const val = i.getValue()
      const status = i.row.original.status
      const barWidth = Math.min(100, Math.max(6, Math.abs(val) * 2.5))
      return (
        <div className="flex items-center justify-end gap-2.5 whitespace-nowrap">
          <span
            className={cn(
              "font-mono tabular-nums font-medium",
              val > 15 ? "text-foreground" : val >= 0 ? "text-foreground" : "text-destructive"
            )}
          >
            {formatPercent(val)}
          </span>
          <span
            className="hidden sm:inline-flex w-14 h-1.5 rounded-full bg-muted overflow-hidden shrink-0"
            aria-hidden="true"
          >
            <span
              className={cn("h-full rounded-full", STATUS_BAR[status] ?? "bg-muted-foreground")}
              style={{ width: `${barWidth}%` }}
            />
          </span>
        </div>
      )
    },
  }),
  col.accessor("status", {
    header: "Статус",
    cell: i => {
      const status = i.getValue()
      return (
        <span className="inline-flex items-center gap-2 text-sm text-foreground whitespace-nowrap">
          <span className={cn("w-1.5 h-1.5 rounded-full shrink-0", STATUS_DOT[status] ?? "bg-border-strong")} />
          <span>{STATUS_LABELS[status] ?? status}</span>
        </span>
      )
    },
  }),
]

type FilterKey = "all" | MarginStatus

const FILTER_OPTIONS: { key: FilterKey; label: string }[] = [
  { key: "all", label: "Все" },
  { key: "green", label: "Норма" },
  { key: "yellow", label: "Внимание" },
  { key: "red", label: "Риск" },
  { key: "loss", label: "Убыток" },
]

export function ResultTable({ items }: { items: MarginItem[] }) {
  const [statusFilter, setStatusFilter] = useState<FilterKey>("all")

  const filteredItems = useMemo(() => {
    if (statusFilter === "all") return items
    return items.filter(item => item.status === statusFilter)
  }, [items, statusFilter])

  const counts = useMemo(() => {
    const map: Record<FilterKey, number> = { all: items.length, green: 0, yellow: 0, red: 0, loss: 0 }
    for (const item of items) {
      if (item.status in map) map[item.status]++
    }
    return map
  }, [items])

  const filterControls = (
    <div
      className="inline-flex items-center rounded-md border border-border-strong bg-surface divide-x divide-border overflow-hidden"
      role="tablist"
      aria-label="Фильтр по статусу маржи"
    >
      {FILTER_OPTIONS.map(opt => {
        const active = statusFilter === opt.key
        return (
          <button
            key={opt.key}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => setStatusFilter(opt.key)}
            className={cn(
              "px-3 h-8 text-xs font-medium transition-colors whitespace-nowrap inline-flex items-center gap-1.5",
              active
                ? "bg-muted text-foreground"
                : "bg-surface text-muted-foreground hover:text-foreground hover:bg-surface-subtle"
            )}
          >
            <span>{opt.label}</span>
            {opt.key === "all" && (
              <span className="font-mono tabular-nums text-[11px] text-muted-foreground">
                {counts.all}
              </span>
            )}
          </button>
        )
      })}
    </div>
  )

  return (
    <DataTable
      data={filteredItems}
      columns={columns}
      searchPlaceholder="Поиск по наименованию или коду..."
      emptyText="Нет позиций по выбранному фильтру"
      pageSize={25}
      extra={filterControls}
    />
  )
}
