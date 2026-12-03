import { cookies } from "next/headers"
import { ContractorTable } from "@/components/contractor/ContractorTable"
import { ContractorPricelistWizard } from "@/components/contractor/ContractorPricelistWizard"
import { INTERNAL_API_URL } from "@/lib/api/server"

async function getContractorPrices(projectId: string) {
  const cookieStore = await cookies()
  const token = cookieStore.get("access_token")
  const res = await fetch(`${INTERNAL_API_URL}/api/v1/projects/${projectId}/contractor-prices`, {
    headers: { Cookie: `access_token=${token?.value}` },
    cache: "no-store",
  })
  if (!res.ok) return []
  return res.json()
}

export default async function ContractorPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  const prices = await getContractorPrices(id)

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h1 className="text-xl font-semibold tracking-tight text-foreground">Расценки подрядчика</h1>
        <p className="text-xs text-muted-foreground">
          Введите цену за единицу — сохранение автоматическое
        </p>
      </div>

      {prices.length === 0 ? (
        <div className="rounded-lg border border-border bg-surface p-8 text-center">
          <p className="text-muted-foreground text-sm">
            Загрузите смету для заполнения расценок подрядчика.
          </p>
        </div>
      ) : (
        <>
          <ContractorPricelistWizard projectId={id} />
          <ContractorTable projectId={id} initial={prices} />
        </>
      )}
    </div>
  )
}
