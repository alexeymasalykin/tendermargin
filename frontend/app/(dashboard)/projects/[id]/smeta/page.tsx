import { cookies } from "next/headers"
import Link from "next/link"
import { redirect } from "next/navigation"
import { SmetaUpload } from "@/components/smeta/SmetaUpload"
import { SmetaTable } from "@/components/smeta/SmetaTable"
import { SmetaAnomaliesBanner } from "@/components/smeta/SmetaAnomaliesBanner"
import { INTERNAL_API_URL } from "@/lib/api/server"
import type { SmetaAnomaliesResponse, SmetaItem, SmetaParseStatus } from "@/types/api"

const PAGE_SIZE = 500

async function getSmetaItems(
  projectId: string,
  page: number
): Promise<{ items: SmetaItem[]; total: number; page: number; page_size: number; pages: number }> {
  const cookieStore = await cookies()
  const token = cookieStore.get("access_token")
  const safeId = encodeURIComponent(projectId)
  const res = await fetch(
    `${INTERNAL_API_URL}/api/v1/projects/${safeId}/smeta/items?page=${page}&page_size=${PAGE_SIZE}`,
    { headers: { Cookie: `access_token=${token?.value}` }, cache: "no-store" }
  )
  if (!res.ok) return { items: [], total: 0, page: 1, page_size: PAGE_SIZE, pages: 0 }
  return res.json()
}

async function getSmetaStatus(projectId: string): Promise<SmetaParseStatus | null> {
  const cookieStore = await cookies()
  const token = cookieStore.get("access_token")
  const safeId = encodeURIComponent(projectId)
  const res = await fetch(
    `${INTERNAL_API_URL}/api/v1/projects/${safeId}/smeta/status`,
    { headers: { Cookie: `access_token=${token?.value}` }, cache: "no-store" }
  )
  if (!res.ok) return null
  return res.json()
}

async function getSmetaAnomalies(projectId: string): Promise<SmetaAnomaliesResponse | null> {
  const cookieStore = await cookies()
  const token = cookieStore.get("access_token")
  const safeId = encodeURIComponent(projectId)
  const res = await fetch(
    `${INTERNAL_API_URL}/api/v1/projects/${safeId}/smeta/anomalies`,
    { headers: { Cookie: `access_token=${token?.value}` }, cache: "no-store" }
  )
  if (!res.ok) return null
  return res.json()
}

export default async function SmetaPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>
  searchParams?: Promise<{ page?: string }>
}) {
  const { id } = await params
  const sp = (await searchParams) ?? {}
  const parsedPage = Number.parseInt(sp.page ?? "1", 10)
  const currentPage = Number.isFinite(parsedPage) && parsedPage >= 1 ? parsedPage : 1

  const [{ items, total, pages }, parseStatus, anomalies] = await Promise.all([
    getSmetaItems(id, currentPage),
    getSmetaStatus(id),
    getSmetaAnomalies(id),
  ])

  if (total > 0 && pages > 0 && currentPage > pages) {
    redirect(`/projects/${encodeURIComponent(id)}/smeta?page=1`)
  }

  return (
    <div className="space-y-4">
      <div className="flex items-baseline justify-between gap-4">
        <h1 className="text-xl font-semibold tracking-tight text-foreground">Смета</h1>
        {total > 0 && (
          <span className="text-xs font-mono tabular-nums text-muted-foreground">
            {total} позиций
          </span>
        )}
      </div>

      {total === 0 ? (
        <SmetaUpload
          projectId={id}
          initialStatus={parseStatus?.status}
          initialError={parseStatus?.error}
        />
      ) : (
        <div className="space-y-4">
          <SmetaAnomaliesBanner data={anomalies} />
          <SmetaTable items={items} />
          {pages > 1 && (
            <div className="flex items-center justify-between text-xs text-muted-foreground pt-1">
              <span className="font-mono tabular-nums">
                Страница {currentPage} из {pages} (всего {total} позиций)
              </span>
              <div className="flex gap-2">
                {currentPage > 1 && (
                  <Link
                    href={`/projects/${id}/smeta?page=${currentPage - 1}`}
                    className="px-3 py-1.5 border border-border-strong bg-surface rounded-md text-foreground hover:bg-surface-subtle transition-colors"
                  >
                    Предыдущая
                  </Link>
                )}
                {currentPage < pages && (
                  <Link
                    href={`/projects/${id}/smeta?page=${currentPage + 1}`}
                    className="px-3 py-1.5 border border-border-strong bg-surface rounded-md text-foreground hover:bg-surface-subtle transition-colors"
                  >
                    Следующая
                  </Link>
                )}
              </div>
            </div>
          )}
          <details className="text-sm">
            <summary className="cursor-pointer text-xs text-muted-foreground hover:text-foreground transition-colors">
              Загрузить новую смету
            </summary>
            <div className="mt-3 p-4 border border-warning/40 rounded-lg bg-surface">
              <p className="text-xs text-warning mb-3 font-medium">
                Загрузка новой сметы удалит текущие расценки, прайсы и расчёт маржи.
              </p>
              <SmetaUpload projectId={id} />
            </div>
          </details>
        </div>
      )}
    </div>
  )
}
