"use client"
import { useCallback, useEffect, useRef, useState } from "react"
import { Plus, Search, Trash2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { api } from "@/lib/api"
import { cn } from "@/lib/utils"
import { toast } from "sonner"
import type { ContractorLibraryItem, SupplierLibraryItem } from "@/types/api"

type Tab = "contractor" | "supplier"

export function PriceLibraryManager() {
  const [tab, setTab] = useState<Tab>("contractor")
  const [query, setQuery] = useState("")
  const [loading, setLoading] = useState(true)

  const [contractorItems, setContractorItems] = useState<ContractorLibraryItem[]>([])
  const [supplierItems, setSupplierItems] = useState<SupplierLibraryItem[]>([])
  const [drafts, setDrafts] = useState<Record<string, string>>({})

  const requestIdRef = useRef(0)

  // Add-entry form state
  const [newCode, setNewCode] = useState("")
  const [newName, setNewName] = useState("")
  const [newSupplierName, setNewSupplierName] = useState("")
  const [newUnit, setNewUnit] = useState("")
  const [newPrice, setNewPrice] = useState("")
  const [submitting, setSubmitting] = useState(false)

  const fetchItems = useCallback(async (activeTab: Tab, q: string) => {
    const reqId = ++requestIdRef.current
    setLoading(true)
    try {
      if (activeTab === "contractor") {
        const data = await api.library.listContractor(q)
        if (requestIdRef.current !== reqId) return
        setContractorItems(data)
        setDrafts(
          Object.fromEntries(data.map(x => [x.id, x.price != null ? String(x.price) : ""]))
        )
      } else {
        const data = await api.library.listSupplier(q)
        if (requestIdRef.current !== reqId) return
        setSupplierItems(data)
        setDrafts(Object.fromEntries(data.map(x => [x.id, String(x.price)])))
      }
    } catch {
      if (requestIdRef.current !== reqId) return
      toast.error("Не удалось загрузить справочник")
    } finally {
      if (requestIdRef.current === reqId) {
        setLoading(false)
      }
    }
  }, [])

  useEffect(() => {
    setLoading(true)
    const timer = setTimeout(() => {
      fetchItems(tab, query)
    }, 200)
    return () => clearTimeout(timer)
  }, [tab, query, fetchItems])

  async function handleAdd(e: React.FormEvent) {
    e.preventDefault()
    const price = parseFloat(newPrice.replace(",", "."))
    if (isNaN(price) || price < 0) {
      toast.error("Введите корректную цену")
      return
    }

    const activeTab = tab
    setSubmitting(true)
    try {
      if (activeTab === "contractor") {
        if (!newCode.trim() || !newName.trim()) {
          toast.error("Укажите шифр ФСНБ и наименование работы")
          return
        }
        await api.library.upsertContractor({
          fsnb_code: newCode.trim(),
          name: newName.trim(),
          unit: newUnit.trim(),
          price,
        })
      } else {
        if (!newName.trim()) {
          toast.error("Укажите наименование материала")
          return
        }
        await api.library.upsertSupplier({
          name: newName.trim(),
          supplier_name: newSupplierName.trim() || newName.trim(),
          unit: newUnit.trim(),
          price,
        })
      }
      setNewCode("")
      setNewName("")
      setNewSupplierName("")
      setNewUnit("")
      setNewPrice("")
      toast.success("Сохранено в библиотеку")
      await fetchItems(activeTab, query)
    } catch {
      toast.error("Ошибка сохранения")
    } finally {
      setSubmitting(false)
    }
  }

  async function handleContractorPriceBlur(item: ContractorLibraryItem) {
    const raw = (drafts[item.id] ?? "").trim()
    const v = parseFloat(raw.replace(",", "."))
    if (isNaN(v) || v < 0) {
      setDrafts(prev => ({ ...prev, [item.id]: item.price != null ? String(item.price) : "" }))
      return
    }
    if (v === item.price) return
    try {
      const updated = await api.library.updateContractor(item.id, { price: v })
      setContractorItems(prev => prev.map(x => (x.id === item.id ? updated : x)))
      setDrafts(prev => ({ ...prev, [item.id]: updated.price != null ? String(updated.price) : "" }))
      toast.success("Цена обновлена", { duration: 1500 })
    } catch {
      setDrafts(prev => ({ ...prev, [item.id]: item.price != null ? String(item.price) : "" }))
      toast.error("Ошибка обновления")
    }
  }

  async function handleSupplierPriceBlur(item: SupplierLibraryItem) {
    const raw = (drafts[item.id] ?? "").trim()
    const v = parseFloat(raw.replace(",", "."))
    if (isNaN(v) || v < 0) {
      setDrafts(prev => ({ ...prev, [item.id]: String(item.price) }))
      return
    }
    if (v === item.price) return
    try {
      const updated = await api.library.updateSupplier(item.id, { price: v })
      setSupplierItems(prev => prev.map(x => (x.id === item.id ? updated : x)))
      setDrafts(prev => ({ ...prev, [item.id]: String(updated.price) }))
      toast.success("Цена обновлена", { duration: 1500 })
    } catch {
      setDrafts(prev => ({ ...prev, [item.id]: String(item.price) }))
      toast.error("Ошибка обновления")
    }
  }

  async function handleDelete(id: string) {
    try {
      if (tab === "contractor") {
        await api.library.deleteContractor(id)
        setContractorItems(prev => prev.filter(x => x.id !== id))
      } else {
        await api.library.deleteSupplier(id)
        setSupplierItems(prev => prev.filter(x => x.id !== id))
      }
      toast.success("Удалено", { duration: 1500 })
    } catch {
      toast.error("Ошибка удаления")
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-lg border border-border bg-muted/40 p-1">
          <button
            type="button"
            onClick={() => setTab("contractor")}
            className={cn(
              "px-3 py-1.5 rounded-md text-xs font-medium transition-colors",
              tab === "contractor"
                ? "bg-surface text-foreground shadow-sm"
                : "text-muted-foreground hover:text-foreground"
            )}
          >
            Расценки подрядчика (работы)
          </button>
          <button
            type="button"
            onClick={() => setTab("supplier")}
            className={cn(
              "px-3 py-1.5 rounded-md text-xs font-medium transition-colors",
              tab === "supplier"
                ? "bg-surface text-foreground shadow-sm"
                : "text-muted-foreground hover:text-foreground"
            )}
          >
            Цены поставщиков (материалы)
          </button>
        </div>

        <div className="relative w-full sm:w-64">
          <Search className="w-3.5 h-3.5 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={query}
            onChange={e => setQuery(e.target.value)}
            placeholder="Поиск по коду или названию..."
            className="w-full pl-8 pr-3 py-1.5 rounded-md border border-border bg-surface text-sm focus:outline-none focus:ring-1 focus:ring-primary"
          />
        </div>
      </div>

      {/* Quick-add form */}
      <form
        onSubmit={handleAdd}
        className="rounded-lg border border-border bg-surface p-4 grid grid-cols-1 sm:grid-cols-12 gap-2.5 items-end"
      >
        {tab === "contractor" && (
          <label className="sm:col-span-2 space-y-1 text-xs">
            <span className="text-muted-foreground">Шифр ФСНБ</span>
            <input
              type="text"
              value={newCode}
              onChange={e => setNewCode(e.target.value)}
              placeholder="ГЭСН15-02-..."
              className="w-full px-2.5 py-1.5 rounded border border-border bg-background font-mono text-sm"
            />
          </label>
        )}

        <label className={cn(tab === "contractor" ? "sm:col-span-5" : "sm:col-span-4", "space-y-1 text-xs")}>
          <span className="text-muted-foreground">
            {tab === "contractor" ? "Наименование работы" : "Наименование в смете"}
          </span>
          <input
            type="text"
            value={newName}
            onChange={e => setNewName(e.target.value)}
            placeholder={tab === "contractor" ? "Штукатурка стен..." : "Кабель ВВГнг 3х1,5"}
            className="w-full px-2.5 py-1.5 rounded border border-border bg-background text-sm"
          />
        </label>

        {tab === "supplier" && (
          <label className="sm:col-span-3 space-y-1 text-xs">
            <span className="text-muted-foreground">Название у поставщика</span>
            <input
              type="text"
              value={newSupplierName}
              onChange={e => setNewSupplierName(e.target.value)}
              placeholder="опционально"
              className="w-full px-2.5 py-1.5 rounded border border-border bg-background text-sm"
            />
          </label>
        )}

        <label className="sm:col-span-1 space-y-1 text-xs">
          <span className="text-muted-foreground">Ед.</span>
          <input
            type="text"
            value={newUnit}
            onChange={e => setNewUnit(e.target.value)}
            placeholder="м²"
            className="w-full px-2.5 py-1.5 rounded border border-border bg-background text-sm"
          />
        </label>

        <label className="sm:col-span-2 space-y-1 text-xs">
          <span className="text-muted-foreground">Цена, ₽</span>
          <input
            type="number"
            min={0}
            step="any"
            value={newPrice}
            onChange={e => setNewPrice(e.target.value)}
            placeholder="0.00"
            className="w-full px-2.5 py-1.5 rounded border border-border bg-background font-mono text-sm"
          />
        </label>

        <div className="sm:col-span-2">
          <Button type="submit" size="sm" className="w-full" disabled={submitting}>
            <Plus className="w-3.5 h-3.5 mr-1" />
            Добавить
          </Button>
        </div>
      </form>

      {/* Table */}
      <div className="rounded-lg border border-border bg-surface overflow-x-auto">
        {loading ? (
          <div className="p-6 text-sm text-muted-foreground text-center">Загрузка...</div>
        ) : tab === "contractor" ? (
          contractorItems.length === 0 ? (
            <div className="p-8 text-sm text-muted-foreground text-center">
              Библиотека расценок подрядчика пока пуста. Расценки автоматически сохраняются при заполнении проектов или добавляются выше.
            </div>
          ) : (
            <table className="w-full text-sm">
              <thead className="bg-muted/50">
                <tr>
                  <th className="px-4 py-2.5 text-left font-medium text-muted-foreground">Шифр</th>
                  <th className="px-4 py-2.5 text-left font-medium text-muted-foreground">Наименование</th>
                  <th className="px-4 py-2.5 text-left font-medium text-muted-foreground">Ед.</th>
                  <th className="px-4 py-2.5 text-right font-medium text-muted-foreground">Цена, ₽</th>
                  <th className="px-4 py-2.5 text-right font-medium text-muted-foreground w-12" />
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {contractorItems.map(item => (
                  <tr key={item.id} className="hover:bg-muted/20">
                    <td className="px-4 py-2.5 font-mono text-xs text-muted-foreground whitespace-nowrap">
                      {item.fsnb_code}
                    </td>
                    <td className="px-4 py-2.5 font-medium">{item.name}</td>
                    <td className="px-4 py-2.5 text-muted-foreground">{item.unit || "—"}</td>
                    <td className="px-4 py-2.5 text-right">
                      <input
                        type="number"
                        min={0}
                        step="any"
                        value={drafts[item.id] ?? ""}
                        onChange={e => setDrafts(prev => ({ ...prev, [item.id]: e.target.value }))}
                        onBlur={() => handleContractorPriceBlur(item)}
                        onKeyDown={e => {
                          if (e.key === "Enter") (e.target as HTMLInputElement).blur()
                        }}
                        className="w-28 px-2 py-1 text-right font-mono tabular-nums text-sm rounded border border-border bg-background focus:border-primary focus:outline-none"
                      />
                    </td>
                    <td className="px-4 py-2.5 text-right">
                      <button
                        type="button"
                        onClick={() => handleDelete(item.id)}
                        title="Удалить из библиотеки"
                        className="p-1.5 rounded text-muted-foreground hover:text-destructive hover:bg-destructive/10"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )
        ) : supplierItems.length === 0 ? (
          <div className="p-8 text-sm text-muted-foreground text-center">
            Библиотека цен поставщиков пока пуста. Подтверждённые цены из прайсов сохраняются сюда автоматически.
          </div>
        ) : (
          <table className="w-full text-sm">
            <thead className="bg-muted/50">
              <tr>
                <th className="px-4 py-2.5 text-left font-medium text-muted-foreground">Материал (смета)</th>
                <th className="px-4 py-2.5 text-left font-medium text-muted-foreground">Позиция поставщика</th>
                <th className="px-4 py-2.5 text-left font-medium text-muted-foreground">Ед.</th>
                <th className="px-4 py-2.5 text-right font-medium text-muted-foreground">Цена, ₽</th>
                <th className="px-4 py-2.5 text-right font-medium text-muted-foreground w-12" />
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {supplierItems.map(item => (
                <tr key={item.id} className="hover:bg-muted/20">
                  <td className="px-4 py-2.5 font-medium">{item.normalized_name}</td>
                  <td className="px-4 py-2.5 text-muted-foreground">{item.supplier_name || "—"}</td>
                  <td className="px-4 py-2.5 text-muted-foreground">{item.unit || "—"}</td>
                  <td className="px-4 py-2.5 text-right">
                    <input
                      type="number"
                      min={0}
                      step="any"
                      value={drafts[item.id] ?? ""}
                      onChange={e => setDrafts(prev => ({ ...prev, [item.id]: e.target.value }))}
                      onBlur={() => handleSupplierPriceBlur(item)}
                      onKeyDown={e => {
                        if (e.key === "Enter") (e.target as HTMLInputElement).blur()
                      }}
                      className="w-28 px-2 py-1 text-right font-mono tabular-nums text-sm rounded border border-border bg-background focus:border-primary focus:outline-none"
                    />
                  </td>
                  <td className="px-4 py-2.5 text-right">
                    <button
                      type="button"
                      onClick={() => handleDelete(item.id)}
                      title="Удалить из библиотеки"
                      className="p-1.5 rounded text-muted-foreground hover:text-destructive hover:bg-destructive/10"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
