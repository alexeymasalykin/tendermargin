import { RegisterForm } from "@/components/auth/RegisterForm"
import Link from "next/link"

export default function RegisterPage() {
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
        <h1 className="text-xl font-semibold tracking-tight text-foreground">Регистрация</h1>
      </div>
      <RegisterForm />
      <p className="text-xs text-center text-muted-foreground">
        Уже есть аккаунт?{" "}
        <Link href="/login" className="text-primary font-medium hover:underline">
          Войти
        </Link>
      </p>
    </div>
  )
}
