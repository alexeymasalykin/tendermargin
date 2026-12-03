import { cookies } from "next/headers"
import { MaterialsTable } from "@/components/materials/MaterialsTable"
import type { Material } from "@/types/api"
import { INTERNAL_API_URL } from "@/lib/api/server"

async function getMaterials(projectId: string): Promise<Material[]> {
  const cookieStore = await cookies()
  const token = cookieStore.get("access_token")
  const res = await fetch(`${INTERNAL_API_URL}/api/v1/projects/${projectId}/materials`, {
    headers: { Cookie: `access_token=${token?.value}` },
    cache: "no-store",
  })
  if (!res.ok) return []
  return res.json()
}

export default async function MaterialsPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  const materials = await getMaterials(id)
  const filled = materials.filter(m => m.supplier_price != null).length

  return (
    <div className="space-y-4">
      <div className="flex items-baseline justify-between gap-4">
        <h1 className="text-xl font-semibold tracking-tight text-foreground">Материалы</h1>
        {materials.length > 0 && (
          <p className="text-xs font-mono tabular-nums text-muted-foreground">
            Цены: {filled} / {materials.length} заполнено
          </p>
        )}
      </div>

      {materials.length === 0 ? (
        <div className="rounded-lg border border-border bg-surface p-8 text-center">
          <p className="text-muted-foreground text-sm">
            Загрузите смету для формирования ведомости материалов.
          </p>
        </div>
      ) : (
        <MaterialsTable data={materials} projectId={id} />
      )}
    </div>
  )
}
