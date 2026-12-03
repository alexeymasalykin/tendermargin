import { cookies } from "next/headers"
import { PricelistWizard } from "@/components/pricelist/PricelistWizard"
import { MappingTable } from "@/components/pricelist/MappingTable"
import { INTERNAL_API_URL } from "@/lib/api/server"

async function getMatches(projectId: string) {
  const cookieStore = await cookies()
  const token = cookieStore.get("access_token")
  const res = await fetch(`${INTERNAL_API_URL}/api/v1/projects/${projectId}/pricelist/matches`, {
    headers: { Cookie: `access_token=${token?.value}` },
    cache: "no-store",
  })
  if (!res.ok) return []
  return res.json()
}

export default async function PricelistPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  const matches = await getMatches(id)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h1 className="text-xl font-semibold tracking-tight text-foreground">Прайсы поставщиков</h1>
        <p className="text-xs text-muted-foreground">
          Загрузите прайс — система автоматически сопоставит позиции со сметой
        </p>
      </div>

      <PricelistWizard projectId={id} />

      {matches.length > 0 && (
        <div className="space-y-3">
          <h2 className="text-sm font-semibold text-foreground">Результаты маппинга</h2>
          <MappingTable projectId={id} initial={matches} />
        </div>
      )}
    </div>
  )
}
