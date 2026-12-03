"use client"
import Link from "next/link"
import { LogOut } from "lucide-react"
import { Button } from "@/components/ui/button"
import { api } from "@/lib/api"
import { useRouter } from "next/navigation"
import { MobileNav } from "./MobileNav"

interface TopBarProps {
  userName: string
  mobileNavItems?: { label: string; href: string; icon: "LayoutDashboard" | "Settings" | "BarChart2" | "FileText" | "Package" | "Wrench" | "ShoppingCart"; status?: string }[]
}

export function TopBar({ userName, mobileNavItems }: TopBarProps) {
  const router = useRouter()
  async function handleLogout() {
    await api.auth.logout()
    router.push("/login")
  }
  return (
    <header className="h-12 border-b border-border bg-surface flex items-center px-4 sm:px-6 gap-3 sticky top-0 z-40">
      <MobileNav items={mobileNavItems} />
      <Link href="/dashboard" className="flex items-center gap-2.5 mr-auto group">
        <span
          className="w-5 h-5 rounded-[4px] bg-foreground flex items-center justify-center shrink-0"
          aria-hidden="true"
        >
          <span className="w-2 h-2 bg-surface rounded-[1px] translate-x-[1px] translate-y-[1px]" />
        </span>
        <span className="font-semibold text-foreground text-[15px] tracking-tight">
          TenderMargin
        </span>
      </Link>
      <span className="text-xs text-muted-foreground hidden sm:inline font-medium">
        {userName}
      </span>
      <Button
        variant="ghost"
        size="sm"
        onClick={handleLogout}
        className="h-8 px-2.5 text-xs text-muted-foreground hover:text-foreground hover:bg-muted/70"
      >
        <LogOut className="w-3.5 h-3.5 sm:mr-1.5" />
        <span className="hidden sm:inline">Выход</span>
      </Button>
    </header>
  )
}
