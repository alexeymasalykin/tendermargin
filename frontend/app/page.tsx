import Link from "next/link"
import { ArrowRight } from "lucide-react"
import { Button } from "@/components/ui/button"

const SAMPLE_ROWS = [
  { name: "Монолитные ж/б стены 200 мм", ceiling: "12 450 000", cost: "9 680 000", margin: "22,2%", dot: "bg-success", status: "Норма" },
  { name: "Навесной вентилируемый фасад", ceiling: "9 120 000", cost: "7 980 000", margin: "12,5%", dot: "bg-warning", status: "Внимание" },
  { name: "Внутренние сети электроснабжения", ceiling: "4 280 000", cost: "4 110 000", margin: "4,0%", dot: "bg-destructive", status: "Риск" },
  { name: "Оконные блоки ПВХ, 2-кам. стеклопакет", ceiling: "5 600 000", cost: "5 890 000", margin: "-5,2%", dot: "bg-destructive", status: "Убыток" },
]

export default function LandingPage() {
  return (
    <div className="min-h-dvh bg-background text-foreground flex flex-col">
      {/* Header */}
      <header className="h-14 border-b border-border bg-surface sticky top-0 z-40">
        <div className="max-w-[1280px] mx-auto h-full px-4 sm:px-6 flex items-center justify-between gap-4">
          <Link href="/" className="flex items-center gap-2.5">
            <span
              className="w-5 h-5 rounded-[4px] bg-foreground flex items-center justify-center shrink-0"
              aria-hidden="true"
            >
              <span className="w-2 h-2 bg-surface rounded-[1px] translate-x-[1px] translate-y-[1px]" />
            </span>
            <span className="font-semibold text-[15px] tracking-tight">TenderMargin</span>
          </Link>
          <div className="flex items-center gap-2">
            <Link href="/login">
              <Button variant="ghost" size="sm" className="h-8 px-3 text-sm text-muted-foreground hover:text-foreground">
                Войти
              </Button>
            </Link>
            <Link href="/register">
              <Button size="sm" className="h-8 px-4 rounded-md bg-primary text-primary-foreground hover:bg-[#0F3F22] shadow-none">
                Открыть калькулятор
              </Button>
            </Link>
          </div>
        </div>
      </header>

      <main className="flex-1">
        {/* Hero */}
        <section className="max-w-[1280px] mx-auto px-4 sm:px-6 pt-12 pb-14 lg:pt-20 lg:pb-20">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-12 items-start">
            <div className="lg:col-span-5 space-y-6">
              <h1 className="text-3xl sm:text-4xl font-bold tracking-tight text-foreground leading-[1.12]">
                Расчёт маржи строительного тендера до рубля
              </h1>
              <p className="text-base text-muted-foreground leading-relaxed max-w-md">
                Загрузите смету ГРАНД-Смета в Excel или PDF, внесите расценки подрядчика и прайсы поставщиков — получите себестоимость, маржу по каждой позиции и цену пол для торгов.
              </p>
              <div className="flex flex-wrap items-center gap-3 pt-1">
                <Link href="/register">
                  <Button
                    size="lg"
                    className="h-10 px-5 rounded-md bg-primary text-primary-foreground hover:bg-[#0F3F22] shadow-none gap-2"
                  >
                    Создать расчёт
                    <ArrowRight className="w-4 h-4" />
                  </Button>
                </Link>
                <Link href="/login">
                  <Button
                    variant="outline"
                    size="lg"
                    className="h-10 px-5 rounded-md border-border-strong bg-surface hover:bg-surface-subtle shadow-none"
                  >
                    Войти в аккаунт
                  </Button>
                </Link>
              </div>
              <p className="text-xs text-muted-foreground pt-2">
                Excel / PDF ГРАНД-Смета · AI-сопоставление прайсов · Экспорт отчёта в XLSX
              </p>
            </div>

            {/* Real product ledger preview */}
            <div className="lg:col-span-7 rounded-lg border border-border bg-surface overflow-hidden">
              <div className="px-5 py-4 border-b border-border flex flex-wrap items-baseline justify-between gap-4">
                <div>
                  <p className="text-xs text-muted-foreground">Пример расчёта · ЖК «Северный квартал»</p>
                  <div className="mt-1.5 flex items-baseline gap-3">
                    <span className="text-2xl sm:text-3xl font-bold font-mono tabular-nums text-primary">19,5%</span>
                    <span className="text-xl sm:text-2xl font-bold font-mono tabular-nums text-foreground">+9 480 000 ₽</span>
                  </div>
                </div>
                <div className="text-xs text-muted-foreground font-mono tabular-nums space-x-3">
                  <span>НМЦК <strong className="text-foreground">48,6 млн ₽</strong></span>
                  <span>Пол <strong className="text-foreground">41,7 млн ₽</strong></span>
                </div>
              </div>

              <div className="px-5 py-3 border-b border-border bg-surface-subtle">
                <div className="h-3.5 w-full rounded-sm overflow-hidden flex gap-0.5 bg-muted">
                  <div className="h-full bg-[#1C1F24]" style={{ width: "80.5%" }} />
                  <div className="h-full bg-primary" style={{ width: "19.5%" }} />
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-xs sm:text-sm border-collapse">
                  <thead className="bg-surface-subtle border-b border-border text-muted-foreground">
                    <tr>
                      <th className="px-4 py-2 text-left font-medium">Позиция</th>
                      <th className="px-4 py-2 text-right font-medium whitespace-nowrap">Потолок ₽</th>
                      <th className="px-4 py-2 text-right font-medium whitespace-nowrap">Маржа %</th>
                      <th className="px-4 py-2 text-left font-medium">Статус</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {SAMPLE_ROWS.map(row => (
                      <tr key={row.name}>
                        <td className="px-4 py-2.5 text-foreground">{row.name}</td>
                        <td className="px-4 py-2.5 text-right font-mono tabular-nums text-muted-foreground whitespace-nowrap">{row.ceiling}</td>
                        <td className="px-4 py-2.5 text-right font-mono tabular-nums font-medium whitespace-nowrap">{row.margin}</td>
                        <td className="px-4 py-2.5 whitespace-nowrap">
                          <span className="inline-flex items-center gap-1.5 text-foreground">
                            <span className={`w-1.5 h-1.5 rounded-full ${row.dot}`} />
                            {row.status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </section>

        {/* Workflow ledger strip */}
        <section className="max-w-[1280px] mx-auto px-4 sm:px-6 pb-16">
          <div className="rounded-lg border border-border bg-surface grid grid-cols-1 md:grid-cols-3 divide-y md:divide-y-0 md:divide-x divide-border">
            <div className="p-6">
              <span className="font-mono text-xs text-muted-foreground">01</span>
              <h2 className="text-[15px] font-semibold text-foreground mt-2 mb-1.5">Разбор ГРАНД-Сметы</h2>
              <p className="text-sm text-muted-foreground leading-relaxed">
                Автоматическое извлечение разделов, работ, материалов, объёмов и потолочных цен из Excel и PDF.
              </p>
            </div>
            <div className="p-6">
              <span className="font-mono text-xs text-muted-foreground">02</span>
              <h2 className="text-[15px] font-semibold text-foreground mt-2 mb-1.5">Сопоставление с прайсами</h2>
              <p className="text-sm text-muted-foreground leading-relaxed">
                Ввод расценок подрядчика и AI-маппинг прайс-листов поставщиков к материалам сметы с ручной проверкой.
              </p>
            </div>
            <div className="p-6">
              <span className="font-mono text-xs text-muted-foreground">03</span>
              <h2 className="text-[15px] font-semibold text-foreground mt-2 mb-1.5">Маржа и цена пол</h2>
              <p className="text-sm text-muted-foreground leading-relaxed">
                Распределение маржи, фильтрация убыточных позиций, запас снижения на торгах и выгрузка в Excel.
              </p>
            </div>
          </div>
        </section>
      </main>
    </div>
  )
}
