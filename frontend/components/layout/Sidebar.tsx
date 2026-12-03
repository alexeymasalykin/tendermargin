"use client"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { cn } from "@/lib/utils"
import { LayoutDashboard, Settings, BarChart2, FileText, Package, Wrench, ShoppingCart } from "lucide-react"

type IconName = "LayoutDashboard" | "Settings" | "BarChart2" | "FileText" | "Package" | "Wrench" | "ShoppingCart"

const ICON_MAP: Record<IconName, React.ElementType> = {
  LayoutDashboard, Settings, BarChart2, FileText, Package, Wrench, ShoppingCart,
}

interface SidebarItem {
  label: string
  href: string
  icon: IconName
  status?: "not_started" | "in_progress" | "completed" | "locked"
}
interface SidebarProps { projectId?: string; projectSteps?: SidebarItem[] }

const STATUS_DOT: Record<string, string> = {
  not_started: "bg-border-strong",
  in_progress: "bg-warning",
  completed: "bg-success",
  locked: "bg-border",
}

export function Sidebar({ projectSteps }: SidebarProps) {
  const pathname = usePathname()

  // Full-width workspace on project pages: hide dashboard sidebar when no projectSteps are passed
  if (!projectSteps && pathname.startsWith("/projects/")) {
    return null
  }

  const topItems: SidebarItem[] = [
    { label: "Проекты", href: "/dashboard", icon: "LayoutDashboard" },
    { label: "Настройки", href: "/settings", icon: "Settings" },
  ]
  const items = projectSteps ?? topItems

  return (
    <aside className="hidden md:flex w-52 shrink-0 border-r border-border bg-sidebar flex-col">
      <nav className="flex flex-col gap-0.5 p-3 flex-1">
        {items.map(item => {
          const Icon = ICON_MAP[item.icon]
          const isLocked = item.status === "locked"
          const active = item.href === "/dashboard"
            ? pathname === item.href
            : pathname.startsWith(item.href)
          return (
            <Link
              key={item.href}
              href={isLocked ? "#" : item.href}
              aria-disabled={isLocked}
              className={cn(
                "flex items-center gap-2.5 px-3 py-2 rounded-md text-sm transition-colors duration-150",
                active
                  ? "bg-muted text-primary font-medium"
                  : "text-muted-foreground hover:bg-muted/60 hover:text-foreground",
                isLocked && "opacity-40 pointer-events-none cursor-not-allowed"
              )}
            >
              <Icon className={cn("w-4 h-4 shrink-0", active ? "text-primary" : "text-muted-foreground")} />
              <span className="flex-1 truncate">{item.label}</span>
              {item.status && (
                <span
                  className={cn("w-1.5 h-1.5 rounded-full shrink-0", STATUS_DOT[item.status])}
                  title={item.status === "completed" ? "Готово" : item.status === "in_progress" ? "В работе" : item.status === "locked" ? "Заблокировано" : "Не начато"}
                />
              )}
            </Link>
          )
        })}
      </nav>
    </aside>
  )
}
