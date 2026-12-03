import { LoginForm } from "@/components/auth/LoginForm"
import Link from "next/link"

export default function LoginPage() {
  return (
    <div className="w-full max-w-sm space-y-6 p-6 bg-surface rounded-lg border border-border">
      <div className="space-y-3">
        <Link href="/" className="inline-flex items-center gap-2">
          <span
            className="w-5 h-5 rounded-[4px] bg-foreground flex items-center justify-center shrink-0"
            aria-hidden="true"
          >
            <span className="w-2 h-2 bg-surface rounded-[1px] translate-x-[1px] translate-y-[1px]" />
          </span>
          <span className="font-semibold text-sm tracking-tight text-foreground">TenderMargin</span>
        </Link>
        <h1 className="text-xl font-semibold tracking-tight text-foreground">Вход в аккаунт</h1>
      </div>
      <LoginForm />
      <p className="text-xs text-center text-muted-foreground">
        Нет аккаунта?{" "}
        <Link href="/register" className="text-primary font-medium hover:underline">
          Зарегистрироваться
        </Link>
      </p>
    </div>
  )
}
