import Link from "next/link"
import { Lock, ChevronRight } from "lucide-react"
import { cn } from "@/lib/utils"
import type { StepStatus } from "@/types/api"

interface ProgressStepProps {
  number?: number
  label: string
  href: string
  status: StepStatus | "locked"
  detail?: string
  cta?: string
}

const STATUS_DOT: Record<StepStatus | "locked", string> = {
  completed: "bg-success",
  in_progress: "bg-warning",
  not_started: "bg-border-strong",
  locked: "bg-border",
}

const STATUS_TEXT: Record<StepStatus | "locked", string> = {
  completed: "Готово",
  in_progress: "В работе",
  not_started: "Не начато",
  locked: "Недоступно",
}

export function ProgressStep({ number, label, href, status, detail, cta }: ProgressStepProps) {
  const locked = status === "locked"

  const content = (
    <div
      className={cn(
        "flex items-center gap-4 px-4 py-3.5 transition-colors duration-150",
        locked
          ? "opacity-50 cursor-not-allowed"
          : "hover:bg-surface-subtle cursor-pointer"
      )}
    >
      {number != null && (
        <span className="font-mono tabular-nums text-xs text-muted-foreground w-5 shrink-0">
          0{number}
        </span>
      )}
      <div className="flex-1 min-w-0">
        <p className={cn("font-medium text-sm", locked ? "text-muted-foreground" : "text-foreground")}>
          {label}
        </p>
        {detail && (
          <p className="text-xs text-muted-foreground mt-0.5 font-mono tabular-nums">
            {detail}
          </p>
        )}
      </div>
      <span className="hidden sm:inline-flex items-center gap-2 text-xs text-muted-foreground shrink-0">
        <span className={cn("w-1.5 h-1.5 rounded-full shrink-0", STATUS_DOT[status])} />
        <span>{STATUS_TEXT[status]}</span>
      </span>
      {!locked ? (
        <span className="inline-flex items-center gap-1 text-xs font-medium text-primary shrink-0 ml-2">
          {cta ?? "Открыть"}
          <ChevronRight className="w-3.5 h-3.5" />
        </span>
      ) : (
        <Lock className="w-3.5 h-3.5 text-muted-foreground shrink-0 ml-2" />
      )}
    </div>
  )

  if (locked) return content

  return <Link href={href} className="block">{content}</Link>
}
