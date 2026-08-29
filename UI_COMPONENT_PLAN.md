# BambooHR Connector — UI component plan

Источники: `Docs/session-notes/UI_COMPONENT_VOCABULARY.md`, `UI_INTERFACE_STANDARD.md`,
`concepts/panels.md`. Основано на `POST_CONNECT_EXPERIENCE.md` этого приложения.

## 1. Компоненты

| Экран | Примитивы | Почему именно эти |
|---|---|---|
| Sidebar (left) | `ui.Column`(align="start") + `ui.Text`(company) + `ui.Divider` + navigation `ui.ListItem`(Employees/Time Off/Onboarding/Reports) + `ui.Button`("App settings") | Без карточек по стандарту. |
| Employee Directory (center, `center_overlay=True`) | `ui.Stats`(Headcount/New hires this month/Upcoming birthdays) + `ui.Input`(param_name="query", placeholder="Найти сотрудника по имени...", on_submit=Call) + `ui.DataTable`(name, job title, department, hire date; sortable) | Поиск + табличный обзор directory. |
| Employee Detail | Back-button + `ui.KeyValue`(job info/compensation — по правам доступа) + `ui.Tabs`(Personal/Job/Time Off/Documents) + `ui.List`(files, если Documents tab) | `Tabs` разводит разделы профиля сотрудника без загромождения одного экрана. |
| Time Off Requests | `ui.DataTable`(employee, type, dates, status Badge Pending/Approved/Denied; sortable) + `ui.Row`(Button "Approve", "Deny") | Табличная очередь заявок на отпуск с прямыми действиями. |
| Time Off Calendar/Balance | `ui.KeyValue`(balances per policy: vacation/sick/personal) | Простая сводка балансов по типам отпуска. |
| Onboarding/Offboarding Tasks | `ui.List`(tasks с `ui.Toggle` "done" на каждом ListItem) | Задачи онбординга — линейный чек-лист через List+Toggle. |
| Reports (custom/standard) | `ui.Select`(report_id) + `ui.DataTable`(результат отчёта, колонки динамически) | Готовые отчёты BambooHR выгружаются как табличные данные. |
| Org Chart | `ui.Tree`(reporting hierarchy) | Прямая иерархия подчинения — `Tree`. |
| eSignature Task Queue | `ui.List`(documents pending signature) + `ui.Button`("Открыть в BambooHR") | Простой список задач на подпись (сама подпись — во внешнем UI BambooHR, deep-link). |
| App Settings | `ui.Accordion`([Connections+Disconnect, Company Domain, Webhooks CRUD]) | Централизованные настройки по стандарту. |

## 2. User flow (валидно по panel lifecycle)

1. **SESSION INIT** → `__panel__bamboo_sidebar` рендерит company + разделы,
   `auto_action` открывает Employee Directory.
2. Directory: `Input`(query) → `on_submit` → `search_employees` → `refresh_panels`.
3. Клик по строке → `ui.Call(employee_id=...)` → Employee Detail — `Tabs`
   переключает Personal/Job/Time Off/Documents без повторного round-trip
   (данные всех табов приходят одним payload'ом детального handler'а).
4. Time Off Requests: клик "Approve"/"Deny" → `ui.Dialog` подтверждение
   (для Deny обязателен комментарий через `TextArea` внутри Dialog) →
   `ui.Call` → `refresh_panels`.
5. Onboarding Tasks: клик `Toggle` на задаче → `on_cell_edit`-эквивалент —
   прямой `ui.Call` — отмечает выполненной, без Dialog (обратимое действие).
6. Reports: `Select`(report_id) → `on_change` → `refresh_panels` подгружает
   `DataTable` результата.
7. Org Chart: `Tree` разворачивается клиентски; клик на узле → Employee
   Detail того сотрудника.
8. App Settings: доступен из sidebar в любой момент.

## 3. Экраны/карточки (конкретно для этого приложения)

- **Screen: Sidebar** — ListItem секции: Employees, Time Off (Badge pending
  count), Onboarding, Reports.
- **Screen: Employee Directory** — Stats(3) + Input(search) + DataTable(4 кол.).
- **Screen: Employee Detail** — Tabs(4) с KeyValue/List внутри каждого.
- **Screen: Time Off Requests** — DataTable + inline Row(Approve/Deny).
- **Screen: Time Off Balance** — KeyValue(policies).
- **Screen: Onboarding Tasks** — List+Toggle per task.
- **Screen: Reports** — Select + DataTable.
- **Screen: Org Chart** — единый Tree.
- **Screen: App Settings** — Accordion(3 секции).

Ограничение SDK, учтённое в плане: нет визуального drag-drop org builder —
только Tree для чтения иерархии; eSignature сам процесс подписи не
воспроизводится в SDK-примитивах — используется deep-link кнопка во внешний
BambooHR UI.
