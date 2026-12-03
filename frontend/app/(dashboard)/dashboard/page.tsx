import { cookies } from "next/headers"
import { ProjectCard } from "@/components/projects/ProjectCard"
import { CreateProjectDialog } from "@/components/projects/CreateProjectDialog"
import { INTERNAL_API_URL } from "@/lib/api/server"

async function getProjects() {
  const cookieStore = await cookies()
  const token = cookieStore.get("access_token")
  const res = await fetch(`${INTERNAL_API_URL}/api/v1/projects`, {
    headers: { Cookie: `access_token=${token?.value}` },
    cache: "no-store",
  })
  if (!res.ok) return []
  return res.json()
}

export default async function DashboardPage() {
  const projects = await getProjects()
  return (
    <div className="max-w-[1280px] mx-auto">
      <div className="flex items-center justify-between gap-4 pb-5 mb-6 border-b border-border">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-foreground">Проекты</h1>
          {projects.length > 0 && (
            <p className="text-xs text-muted-foreground mt-0.5 font-mono tabular-nums">
              {projects.length} {projects.length === 1 ? "тендер" : projects.length < 5 ? "тендера" : "тендеров"}
            </p>
          )}
        </div>
        <CreateProjectDialog />
      </div>

      {projects.length === 0 ? (
        <div className="rounded-lg border border-border bg-surface px-6 py-14 text-center max-w-md mx-auto mt-10">
          <h2 className="text-base font-semibold text-foreground mb-1.5">Нет расчётов</h2>
          <p className="text-sm text-muted-foreground mb-5 leading-relaxed">
            Создайте первый проект и загрузите смету ГРАНД-Смета, чтобы рассчитать маржу тендера.
          </p>
          <CreateProjectDialog />
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {projects.map((p: any) => <ProjectCard key={p.id} project={p} />)}
        </div>
      )}
    </div>
  )
}
