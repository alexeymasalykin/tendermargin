import { cookies } from "next/headers"
import { MetricCard } from "@/components/projects/MetricCard"
import { ProgressStep } from "@/components/projects/ProgressStep"
import { formatMoney, formatPercent } from "@/lib/utils"
import type { ProjectDetail } from "@/types/api"
import { INTERNAL_API_URL } from "@/lib/api/server"

async function getProject(id: string): Promise<ProjectDetail> {
  const cookieStore = await cookies()
  const token = cookieStore.get("access_token")
  const res = await fetch(`${INTERNAL_API_URL}/api/v1/projects/${id}`, {
    headers: { Cookie: `access_token=${token?.value}` },
    cache: "no-store",
  })
  return res.json()
}

export default async function ProjectPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  const project = await getProject(id)
  const p = project.progress
  const m = p.margin

  return (
    <div className="max-w-3xl space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-foreground">{project.name}</h1>
        {project.description && (
          <p className="text-sm text-muted-foreground mt-1">{project.description}</p>
        )}
      </div>

      {m.available && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <MetricCard label="Смета (НМЦК)" value={formatMoney(p.smeta.total_sum ?? 0) + " ₽"} />
          <MetricCard label="Прогнозируемая маржа" value={formatPercent(m.margin_pct ?? 0)} highlight />
        </div>
      )}

      <div className="rounded-lg border border-border bg-surface divide-y divide-border overflow-hidden">
        <ProgressStep
          number={1}
          label="Смета"
          href={`/projects/${id}/smeta`}
          status={p.smeta.status}
          detail={p.smeta.item_count ? `${p.smeta.item_count} позиций` : "Не загружена"}
          cta={p.smeta.status === "not_started" ? "Загрузить" : "Открыть"}
        />
        <ProgressStep
          number={2}
          label="Материалы"
          href={`/projects/${id}/materials`}
          status={p.materials.status}
          detail={p.materials.filled != null ? `${p.materials.filled} / ${p.materials.total} с ценами` : undefined}
        />
        <ProgressStep
          number={3}
          label="Расценки подрядчика"
          href={`/projects/${id}/contractor`}
          status={p.contractor.status}
          detail={p.contractor.filled != null ? `${p.contractor.filled} / ${p.contractor.total} заполнено` : undefined}
        />
        <ProgressStep
          number={4}
          label="Прайсы поставщиков"
          href={`/projects/${id}/pricelist`}
          status={p.pricelist.status}
        />
        <ProgressStep
          number={5}
          label="Результат расчёта"
          href={`/projects/${id}/result`}
          status={m.available ? "completed" : "locked"}
        />
      </div>
    </div>
  )
}
