"use client"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { ChevronLeft } from "lucide-react"
import { cn } from "@/lib/utils"

export interface ProjectStepTab {
  number?: number
  label: string
  href: string
  status?: "not_started" | "in_progress" | "completed" | "locked"
}

interface ProjectHeaderBarProps {
  projectId: string
  projectName: string
  steps: ProjectStepTab[]
}

const STATUS_DOT: Record<string, string> = {
  not_started: "bg-border-strong",
  in_progress: "bg-warning",
  completed: "bg-success",
  locked: "bg-border",
}

export function ProjectHeaderBar({ projectId, projectName, steps }: ProjectHeaderBarProps) {
  const pathname = usePathname()
  const isOverview = pathname === `/projects/${projectId}`

  return (
    <div className="border-b border-border bg-surface">
      <div className="max-w-[1440px] mx-auto px-4 sm:px-6 flex items-center justify-between gap-4 min-h-12 overflow-x-auto">
        <div className="flex items-center gap-2 shrink-0 py-2">
          <Link
            href="/dashboard"
            className="text-xs text-muted-foreground hover:text-foreground inline-flex items-center gap-0.5 transition-colors"
            title="Все проекты"
          >
            <ChevronLeft className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Проекты</span>
          </Link>
          <span className="text-border-strong select-none">/</span>
          <Link
            href={`/projects/${projectId}`}
            className={cn(
              "text-sm font-medium px-2.5 py-1 rounded-md border transition-colors max-w-[240px] truncate",
              isOverview
                ? "border-border-strong bg-surface-subtle text-foreground"
                : "border-border bg-surface text-foreground hover:border-border-strong"
            )}
            title={projectName}
          >
            {projectName}
          </Link>
        </div>

        <nav className="flex items-center gap-1 shrink-0" aria-label="Этапы расчёта проекта">
          {steps.map(step => {
            const isLocked = step.status === "locked"
            const active = pathname === step.href || pathname.startsWith(step.href + "/")
            return (
              <Link
                key={step.href}
                href={isLocked ? "#" : step.href}
                aria-disabled={isLocked}
                className={cn(
                  "relative h-12 px-3 inline-flex items-center gap-1.5 text-sm whitespace-nowrap border-b-2 transition-colors",
                  active
                    ? "border-primary text-foreground font-medium"
                    : "border-transparent text-muted-foreground hover:text-foreground",
                  isLocked && "opacity-40 pointer-events-none cursor-not-allowed"
                )}
              >
                {step.number != null && (
                  <span className="font-mono text-xs text-muted-foreground">{step.number}.</span>
                )}
                <span>{step.label}</span>
                {step.status && step.status !== "not_started" && (
                  <span
                    className={cn("w-1.5 h-1.5 rounded-full shrink-0", STATUS_DOT[step.status])}
                    aria-hidden="true"
                  />
                )}
              </Link>
            )
          })}
        </nav>
      </div>
    </div>
  )
}
