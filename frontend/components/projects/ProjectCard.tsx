"use client"
import Link from "next/link"
import { formatPercent, cn } from "@/lib/utils"
import type { ProjectDetail } from "@/types/api"

export function ProjectCard({ project }: { project: ProjectDetail }) {
  const margin = project.progress?.margin
  const smetaDone = project.progress?.smeta?.status !== "not_started"
  const marginPct = margin?.margin_pct

  const dotClass =
    marginPct === undefined
      ? "bg-border-strong"
      : marginPct > 15
      ? "bg-success"
      : marginPct > 5
      ? "bg-warning"
      : "bg-destructive"

  return (
    <Link
      href={`/projects/${project.id}`}
      className="group flex flex-col justify-between rounded-lg border border-border bg-surface p-4 hover:border-border-strong transition-colors h-full"
    >
      <div>
        <h2 className="text-[15px] font-semibold leading-snug text-foreground group-hover:text-primary transition-colors">
          {project.name}
        </h2>
        {project.description && (
          <p className="line-clamp-2 text-xs text-muted-foreground mt-1.5 leading-relaxed">
            {project.description}
          </p>
        )}
      </div>

      <div className="pt-4 mt-4 border-t border-border/70 flex items-center justify-between gap-2 text-xs">
        <div className="inline-flex items-center gap-2">
          {margin?.available && marginPct !== undefined ? (
            <>
              <span className={cn("w-1.5 h-1.5 rounded-full shrink-0", dotClass)} />
              <span className="font-mono tabular-nums font-medium text-foreground">
                Маржа {formatPercent(marginPct)}
              </span>
            </>
          ) : smetaDone ? (
            <span className="text-muted-foreground">Данные не заполнены</span>
          ) : (
            <span className="text-muted-foreground">Новый проект</span>
          )}
        </div>
        <span className="font-mono tabular-nums text-muted-foreground">
          {new Date(project.created_at).toLocaleDateString("ru-RU")}
        </span>
      </div>
    </Link>
  )
}
