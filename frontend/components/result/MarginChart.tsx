"use client"
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Cell, LabelList,
} from "recharts"
import type { MarginItem } from "@/types/api"

interface Bucket {
  label: string
  count: number
  color: string
}

function buildBuckets(items: MarginItem[]): Bucket[] {
  const counts = [0, 0, 0, 0, 0]
  for (const item of items) {
    const pct = item.margin_pct
    if (pct < 0) counts[0]++
    else if (pct < 10) counts[1]++
    else if (pct < 20) counts[2]++
    else if (pct < 30) counts[3]++
    else counts[4]++
  }
  return [
    { label: "<0%", count: counts[0], color: "#B91C1C" },
    { label: "0–10%", count: counts[1], color: "#B45309" },
    { label: "10–20%", count: counts[2], color: "#B45309" },
    { label: "20–30%", count: counts[3], color: "#15803D" },
    { label: ">30%", count: counts[4], color: "#14532D" },
  ]
}

export function MarginChart({ items }: { items: MarginItem[] }) {
  const data = buildBuckets(items)

  return (
    <div className="bg-surface border border-border rounded-lg p-5 flex flex-col h-full">
      <h2 className="text-sm font-medium text-foreground mb-3">
        Распределение маржи по позициям
      </h2>
      <div className="flex-1 min-h-[170px]">
        <ResponsiveContainer width="100%" height={180}>
          <BarChart data={data} margin={{ top: 20, right: 8, left: 8, bottom: 0 }}>
            <CartesianGrid vertical={false} stroke="#E4E2DC" />
            <XAxis
              dataKey="label"
              axisLine={false}
              tickLine={false}
              tick={{ fontSize: 12, fill: "#6B6A65" }}
              dy={6}
            />
            <YAxis hide domain={[0, "dataMax + 4"]} />
            <Tooltip
              cursor={{ fill: "#FAF9F6" }}
              formatter={(value) => [`${value} поз.`, "Количество"]}
              contentStyle={{
                fontSize: 12,
                backgroundColor: "#FFFFFF",
                border: "1px solid #E4E2DC",
                borderRadius: "6px",
                boxShadow: "0 8px 24px -4px rgb(24 24 27 / 0.08)",
              }}
            />
            <Bar dataKey="count" radius={[4, 4, 0, 0]} maxBarSize={56}>
              {data.map((entry, idx) => (
                <Cell key={idx} fill={entry.color} />
              ))}
              <LabelList
                dataKey="count"
                position="top"
                offset={6}
                style={{ fontSize: 12, fill: "#18181B", fontWeight: 500 }}
              />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}
