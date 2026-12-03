import { cookies } from "next/headers"
import Link from "next/link"
import { redirect } from "next/navigation"
import { SmetaUpload } from "@/components/smeta/SmetaUpload"
import { SmetaTable } from "@/components/smeta/SmetaTable"
import { Breadcrumbs } from "@/components/layout/Breadcrumbs"
import { INTERNAL_API_URL } from "@/lib/api/server"
import type { SmetaItem, SmetaParseStatus } from "@/types/api"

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

  const [{ items, total, pages }, parseStatus] = await Promise.all([
    getSmetaItems(id, currentPage),
    getSmetaStatus(id),
  ])

  if (total > 0 && pages > 0 && currentPage > pages) {
    redirect(`/projects/${encodeURIComponent(id)}/smeta?page=1`)
  }

  return (
    <div>
      <Breadcrumbs
        crumbs={[
          { label: "Проекты", href: "/dashboard" },
          { label: "Обзор", href: `/projects/${id}` },
          { label: "Смета" },
        ]}
      />
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-semibold">Смета</h1>
        {total > 0 && <span className="text-sm text-muted-foreground">{total} позиций</span>}
      </div>

      {total === 0 ? (
        <SmetaUpload
          projectId={id}
          initialStatus={parseStatus?.status}
          initialError={parseStatus?.error}
        />
      ) : (
        <div className="space-y-4">
          <SmetaTable items={items} />
          {pages > 1 && (
            <div className="flex items-center justify-between text-sm text-muted-foreground pt-2">
              <span>
                Страница {currentPage} из {pages} (всего {total} позиций)
              </span>
              <div className="flex gap-2">
                {currentPage > 1 && (
                  <Link
                    href={`/projects/${id}/smeta?page=${currentPage - 1}`}
                    className="px-3 py-1.5 border rounded-md hover:bg-muted"
                  >
                    Предыдущая
                  </Link>
                )}
                {currentPage < pages && (
                  <Link
                    href={`/projects/${id}/smeta?page=${currentPage + 1}`}
                    className="px-3 py-1.5 border rounded-md hover:bg-muted"
                  >
                    Следующая
                  </Link>
                )}
              </div>
            </div>
          )}
          <details className="text-sm">
            <summary className="cursor-pointer text-muted-foreground hover:text-foreground">
              Загрузить новую смету
            </summary>
            <div className="mt-3 p-4 border border-warning/50 rounded-lg bg-warning/5">
              <p className="text-sm text-warning mb-3">
                Загрузка новой сметы удалит все текущие данные: расценки, прайсы, результат.
              </p>
              <SmetaUpload projectId={id} />
            </div>
          </details>
        </div>
      )}
    </div>
  )
}
