import { cookies } from "next/headers"
import { ProjectHeaderBar } from "@/components/layout/ProjectHeaderBar"
import type { ProjectDetail } from "@/types/api"
import { INTERNAL_API_URL } from "@/lib/api/server"

async function getProject(id: string): Promise<ProjectDetail | null> {
  const cookieStore = await cookies()
  const token = cookieStore.get("access_token")
  const res = await fetch(`${INTERNAL_API_URL}/api/v1/projects/${id}`, {
    headers: { Cookie: `access_token=${token?.value}` },
    cache: "no-store",
  })
  if (!res.ok) return null
  return res.json()
}

export default async function ProjectLayout({
  children,
  params,
}: {
  children: React.ReactNode
  params: Promise<{ id: string }>
}) {
  const { id } = await params
  const project = await getProject(id)
  if (!project) return <div className="p-6 text-destructive">Проект не найден</div>

  const p = project.progress
  const marginAvailable = p.pricelist.status !== "not_started" || p.contractor.status !== "not_started"

  const steps = [
    { number: 1, label: "Смета", href: `/projects/${id}/smeta`, status: p.smeta.status },
    { number: 2, label: "Материалы", href: `/projects/${id}/materials`, status: p.materials.status },
    { number: 3, label: "Подрядчик", href: `/projects/${id}/contractor`, status: p.contractor.status },
    { number: 4, label: "Прайсы", href: `/projects/${id}/pricelist`, status: p.pricelist.status },
    {
      number: 5,
      label: "Результат",
      href: `/projects/${id}/result`,
      status: marginAvailable
        ? (p.margin.available ? "completed" as const : "in_progress" as const)
        : "locked" as const,
    },
  ]

  return (
    <div className="flex flex-col flex-1 -m-4 sm:-m-6">
      <ProjectHeaderBar projectId={id} projectName={project.name} steps={steps} />
      <div className="flex-1 w-full max-w-[1440px] mx-auto px-4 sm:px-6 py-5">
        {children}
      </div>
    </div>
  )
}
