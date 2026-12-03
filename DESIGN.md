---
name: TenderMargin
description: Warm Swiss-ledger precision workspace for Russian construction tender margin calculation
colors:
  canvas-stone: "#F7F6F2"
  surface-paper: "#FFFFFF"
  surface-subtle: "#FAF9F6"
  surface-muted: "#ECEAE4"
  border-hairline: "#E4E2DC"
  border-strong: "#D1CEC5"
  ink-primary: "#18181B"
  ink-secondary: "#6B6A65"
  ink-tertiary: "#8C8A84"
  forest-primary: "#14532D"
  forest-hover: "#0F3F22"
  forest-positive: "#15803D"
  ochre-warning: "#B45309"
  terracotta-risk: "#B91C1C"
  bar-cost: "#1C1F24"
typography:
  display:
    fontFamily: "Golos Text, IBM Plex Sans, system-ui, sans-serif"
    fontSize: "2rem"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.025em"
  headline:
    fontFamily: "Golos Text, IBM Plex Sans, system-ui, sans-serif"
    fontSize: "1.25rem"
    fontWeight: 600
    lineHeight: 1.25
    letterSpacing: "-0.015em"
  title:
    fontFamily: "Golos Text, IBM Plex Sans, system-ui, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 600
    lineHeight: 1.35
    letterSpacing: "-0.01em"
  body:
    fontFamily: "Golos Text, IBM Plex Sans, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "Golos Text, IBM Plex Sans, system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 500
    lineHeight: 1.3
    letterSpacing: "0.01em"
  numeric:
    fontFamily: "IBM Plex Mono, JetBrains Mono, monospace"
    fontSize: "0.875rem"
    fontWeight: 500
    lineHeight: 1.35
    fontFeature: "tnum"
rounded:
  sm: "4px"
  md: "6px"
  lg: "8px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "16px"
  lg: "24px"
  xl: "32px"
components:
  button-primary:
    backgroundColor: "{colors.forest-primary}"
    textColor: "{colors.surface-paper}"
    rounded: "{rounded.md}"
    padding: "8px 16px"
    height: "36px"
  button-primary-hover:
    backgroundColor: "{colors.forest-hover}"
    textColor: "{colors.surface-paper}"
  panel:
    backgroundColor: "{colors.surface-paper}"
    textColor: "{colors.ink-primary}"
    rounded: "{rounded.lg}"
    padding: "20px"
  filter-tab-active:
    backgroundColor: "{colors.surface-muted}"
    textColor: "{colors.ink-primary}"
    rounded: "{rounded.sm}"
    padding: "6px 12px"
  table-header:
    backgroundColor: "{colors.surface-subtle}"
    textColor: "{colors.ink-secondary}"
    height: "36px"
  table-row:
    backgroundColor: "{colors.surface-paper}"
    textColor: "{colors.ink-primary}"
    height: "38px"
---

# Design System — TenderMargin

## Overview

**Визуальный мир:** «Архитектурный реестр + Инженерный стол» — гибрид швейцарской финансовой точности и плотного табличного рабочего стола.

- **Режим рабочих экранов (`/projects/[id]/*`, `/dashboard`, `/settings`):** `Operate` — максимальная читаемость цифр, минимум визуального шума, 100% ширины под сметные таблицы.
- **Режим лендинга (`/`):** `Persuade` в той же тёплой палитре — вместо шаблонных иконок и градиентов показывает реальный интерфейс расчёта маржи.
- **Главный принцип:** плоская архитектурная иерархия за счёт тёплого фона `#F7F6F2`, белых листов `#FFFFFF` и тонких границ `#E4E2DC` (без теней-подушек и декоративных эффектов).

## Colors

### Палитра поверхностей и текста
- **Фон холста (`canvas-stone`):** `#F7F6F2` — тёплый камень/бумага, снижает усталость глаз при дневной работе рядом с Excel.
- **Рабочая поверхность (`surface-paper`):** `#FFFFFF` — панели сводки, таблицы, верхняя шапка.
- **Заголовки таблиц и второстепенный фон (`surface-subtle`):** `#FAF9F6`.
- **Активные сегментные фильтры и треки прогресс-баров (`surface-muted`):** `#ECEAE4`.
- **Границы (`border-hairline`):** `#E4E2DC` (основные 1px рамки и горизонтальные разделители строк); `#D1CEC5` для инпутов и контролов.
- **Текст:** основной `#18181B` (`ink-primary`), вторичный `#6B6A65` (`ink-secondary`), плейсхолдеры и неактивные подписи `#8C8A84` (`ink-tertiary`).

### Бренд и семантика маржи
- **Единственный бренд-акцент (`forest-primary`):** `#14532D` (hover `#0F3F22`) — главная кнопка действия (`Экспорт в Excel`, `Создать проект`), подчёркивание активной вкладки, позитивный итоговый процент маржи.
- **Норма (`forest-positive`):** `#15803D` — маржа `> 15%`.
- **Внимание (`ochre-warning`):** `#B45309` — маржа `5%–15%`.
- **Риск / Убыток (`terracotta-risk`):** `#B91C1C` — маржа `< 5%` или отрицательная.
- **Шкала себестоимости (`bar-cost`):** `#1C1F24` — контрастная полоса себестоимости рядом с хвойно-зелёной полосой маржи.

## Typography

- **Основной шрифт (кириллица):** `Golos Text` (подключать через `next/font/google`, веса 400/500/600/700; fallback `IBM Plex Sans, system-ui, sans-serif`).
- **Числа и коды:** `IBM Plex Mono` (веса 400/500/600) или `Golos Text` с обязательным `font-variant-numeric: tabular-nums` на всех суммах, процентах и счётчиках.
- **Выравнивание:** текстовые колонки и заголовки — по левому краю; числовые колонки (`Потолок ₽`, `Себестоимость ₽`, `Маржа %`) — строго по правому краю.
- **Шкала:**
  - Крупный KPI (`19,5%`, `+9 480 000 ₽`): `32px`, `700`, `-0.025em`.
  - Заголовок экрана / панели: `16px–20px`, `600`.
  - Строки таблицы и основной текст: `14px`, `400` (`500` для сумм и итогов).
  - Подписи полей и заголовки колонок: `12px–13px`, `500`, цвет `#6B6A65` (без фоновых плашек-кикеров).

## Layout

- **Без левого сайдбара в рабочем пространстве проекта (`/projects/[id]/*`):** 100% ширины экрана отдаётся сводке и таблице.
- **Верхняя шапка (`48px`):**
  - Слева: минималистичный геометрический знак + `TenderMargin` + переключатель текущего проекта (`ЖК «Северный квартал» — корп. 3 ▾`).
  - По центру: горизонтальные вкладки 5 шагов (`1. Смета`, `2. Материалы`, `3. Подрядчик`, `4. Прайсы`, `5. Результат`) — активная вкладка выделена тёмным текстом и нижней линией `2px solid #14532D`.
  - Справа: основная кнопка действия экрана (например, `Экспорт в Excel`) и компактное меню профиля/выхода.
- **Контейнер контента:** `max-w-[1440px] mx-auto px-6 py-5`, вертикальный ритм между блоками `16px`.
- **Верхняя сплит-сводка (`/result`):** сетка `grid-cols-1 lg:grid-cols-12 gap-4` (левая панель `lg:col-span-7` — итоговая маржа, стек-бар «Себестоимость vs Маржа» и строка `НМЦК · Макс. снижение · Цена пол`; правая панель `lg:col-span-5` — гистограмма распределения позиций по диапазонам маржи).
- **Адаптивность:** на экранах `< 1024px` сплит-сводка складывается вертикально, шаги проекта переходят в горизонтальный скролл без переноса строк, таблица скроллится горизонтально с сохранением читаемых колонок.

## Elevation & Depth

- **Плоская слоистость без теней:** `box-shadow: none` для всех панелей, таблиц, кнопок и фильтров.
- Глубина задаётся исключительно разницей тонов (`#F7F6F2` холст → `#FFFFFF` панель → `#FAF9F6` шапка таблицы) и тонкими `1px` границами `#E4E2DC`.
- Тень допустима только для всплывающих слоёв (dropdown, dialog/modal, toast): мягкая нейтральная `0 8px 24px -4px rgb(24 24 27 / 0.08)` + `1px solid #E4E2DC`.

## Shapes

- Сдержанная инженерная геометрия:
  - Внешние панели и таблица: `rounded-lg` (`8px`).
  - Кнопки, инпуты, переключатель проекта: `rounded-md` (`6px`).
  - Сегментные фильтры и внутренние полосы графиков: `rounded-sm` (`4px`).
- Никаких `rounded-2xl` / `rounded-full` карточек и пилюль-кикеров.

## Components

- **Главная кнопка (`button-primary`):** фон `#14532D`, белый текст, `h-9 px-4 rounded-md text-sm font-medium`, hover `#0F3F22`, без тени.
- **Сплит-сводка маржи:** подпись `Прогнозируемая маржа` чистым текстом (`13px`, `#6B6A65`, **без фоновой плашки**), под ней крупные цифры `19,5%` (`#14532D`) и `+9 480 000 ₽` (`#18181B`), стек-бар высоты `20px` (`#1C1F24` + `#14532D` с 2px белым зазором), внизу строка мета-метрик через `·`.
- **Таблица позиций (`ResultTable` / `DataTable`):**
  - Вверху тулбар: слева сегментные фильтры (`Все 142`, `Норма`, `Внимание`, `Риск`, `Убыток`) в общей рамке `1px solid #D1CEC5`, справа поиск.
  - Строки плотные (`38px`), горизонтальные разделители `1px solid #E4E2DC`, вертикальные разделители либо отсутствуют, либо ультра-лёгкие (`#F0EEE8`), hover строки `#FAF9F6`.
  - Колонка `Маржа %`: число справа + компактный инлайн-бар шириной `56px` и высотой `6px` на треке `#ECEAE4`.
  - Колонка `Статус`: **только цветная точка `6px` + обычный тёмный текст** (`• Норма`, `• Внимание`, `• Риск`, `• Убыток`) — никаких залитых пастельных бейджей.
- **Браузерные поверхности:** кастомный `::selection` (лёгкий оттенок `#14532D` 15%), тонкие скроллбары в тон `#D1CEC5`, чёткий `:focus-visible` (`2px solid #14532D`, `outline-offset: 2px`).

## Do's and Don'ts

### Делать
- Использовать `#F7F6F2` + `#FFFFFF` + `#E4E2DC` + `#14532D` на всех экранах (рабочие страницы, дашборд, настройки, авторизация, лендинг).
- Выравнивать все суммы и проценты по правому краю с `tabular-nums`.
- Подключать шрифты через `next/font/google` (не `@import url()` в CSS).

### Запрещено (антислоп-ограничения)
- Запрещены дефолтные Tailwind `blue-600` (`#2563EB`) и `orange-600` (`#EA580C`), градиентные фоны и градиентный текст.
- Запрещены `backdrop-blur` на шапках, тени-подушки (`shadow-card`, `shadow-md`) на панелях и карточках.
- Запрещены залитые цветные бейджи-пилюли для статусов в таблице, пилюли-кикеры над заголовками и сетки из 3 одинаковых карточек «цветной квадрат с иконкой + заголовок + текст».
- Запрещены вертикальные акцентные «палочки слева» у активных пунктов меню и вложенные карточки внутри карточек.
