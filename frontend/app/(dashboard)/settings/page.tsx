import { PriceLibraryManager } from "@/components/settings/PriceLibraryManager"

export default function SettingsPage() {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h1 className="text-xl font-semibold tracking-tight text-foreground">
          Библиотеки цен и настройки
        </h1>
        <p className="text-xs text-muted-foreground">
          Сохранённые расценки и цены поставщиков автоматически подставляются в новые проекты
        </p>
      </div>
      <PriceLibraryManager />
    </div>
  )
}
