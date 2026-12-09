# Локальный аудит безопасности

- Значения SQL-фильтров передаются через параметры Psycopg. Имена отчётов, таблиц и форматов выбираются из реестра. Динамическая схема ETL строится из известных полей.
- В FastAPI фильтры проверяются Pydantic. Ответ ошибки содержит публичное сообщение и идентификатор запроса. Журнал ETL записывает тип исключения, чтобы сырая ошибка базы или входного файла не попала в API мониторинга.
- CORS по умолчанию разрешает локальные адреса Vite. Wildcard с credentials запрещён валидатором. API использует READ ONLY и ограничение времени запроса. Недоступность БД и тайм-аут имеют отдельные статусы.
- URL подключения хранится как SecretStr и берётся из окружения. Отчёты его не содержат. Файлы окружения, ключи, датасеты, node_modules, временные базы и результаты инструментов исключены из Git.
- CSV нейтрализует опасные префиксы строковых ячеек. Скачивание проверяет заголовок имени файла. React отображает значения как текст.

## Зависимости

### Заключительная проверка npm, 9 декабря 2026 года

Исходный полный аудит вернул 18 записей пакетов (10 moderate, 4 high, 4 critical). npm учитывает также пакеты, которые зависят от уязвимого пакета, поэтому это число отличается от количества отдельных advisories. Production-аудит после обновления React Router до 7.18.7 вернул ноль.

После обновления `npm audit --include=dev` и `npm audit --omit=dev --audit-level=high` вернули **0** находок. В lock-файле зафиксированы Playwright 1.65.2, Vite 7.3.8, Vitest и coverage-v8 4.1.12, typescript-eslint 8.75.0, Tailwind и его Vite-плагин 4.1.18, cross-spawn 7.1.2 и minimatch 11.0.12 в цепочке typescript-eslint. Аудит npm относится к графу приложения на дату проверки. Для Airflow, Nginx, ОС образов и самого npm CLI требуются отдельные проверки.

| Цепочка исходных находок | Условия и применимость | Исправление |
| --- | --- | --- |
| `@playwright/test → playwright` | Ошибка проверки сертификата при скачивании браузеров. Непосредственно относится к ранее использовавшейся установке Chromium в CI. [GHSA-7mvr-c777-76hp](https://github.com/advisories/GHSA-7mvr-c777-76hp) | Обновить Playwright и проверить установку Chromium в CI. |
| `vite` | Для утечки файлов требуется доступ к dev-серверу или его WebSocket. Риски запуска редактора зависят от ОС, редактора и доступности middleware. ProductPulse привязывает Vite к loopback, а production-сборку обслуживает Nginx. [GHSA-p9ff-h696-f583](https://github.com/advisories/GHSA-p9ff-h696-f583) · [GHSA-587h-7wmj-h5pm](https://github.com/advisories/GHSA-587h-7wmj-h5pm) | Обновить Vite в ветке 7.x. |
| `vitest → @vitest/mocker, tinypool` и `@vitest/coverage-v8 → vitest` | Уязвимый UI-сервер или доступный интерфейс mock-регистрации создаёт риск чтения файлов и выполнения кода. Для Tinypool требуется недоверенный ввод в параметрах worker или загрязнение прототипа в вызывающем процессе. Проект использует локальный `vitest run` с jsdom, фиксированными настройками и без UI-сервера. [GHSA-5xrq-8626-4rwp](https://github.com/advisories/GHSA-5xrq-8626-4rwp) · [GHSA-82fw-gwwq-j7x9](https://github.com/advisories/GHSA-82fw-gwwq-j7x9) · [GHSA-qxg6-89mg-rqv8](https://github.com/advisories/GHSA-qxg6-89mg-rqv8) · [GHSA-85c8-ppgw-ccpr](https://github.com/advisories/GHSA-85c8-ppgw-ccpr) | Обновить Vitest и coverage-v8 вместе до 4.1.12. Ветка 3.x не включает исправления mocker. Новая версия также исключает Tinypool из графа. |
| `@vitest/coverage-v8 → test-exclude → glob, minimatch` | Ошибки отмены обхода, исключений и экранирования проявляются при обработке файловых деревьев и шаблонов. Проект использует фиксированные шаблоны покрытия и проверяет файлы репозитория. [GHSA-3g3m-2fjr-6pw4](https://github.com/advisories/GHSA-3g3m-2fjr-6pw4) · [GHSA-c6wh-w8c3-cv3g](https://github.com/advisories/GHSA-c6wh-w8c3-cv3g) | Coverage-v8 4.1.12 исключает цепочку test-exclude из графа. |
| `typescript-eslint → parser / eslint-plugin / type-utils / utils → typescript-estree → minimatch` | Отказ в обслуживании и некорректный выбор файлов зависят от обрабатываемых glob-шаблонов, путей и контекста экранирования. Цепочка относится к линтингу проекта. [GHSA-g3hv-75wg-m249](https://github.com/advisories/GHSA-g3hv-75wg-m249) · [GHSA-c859-jr93-m5j4](https://github.com/advisories/GHSA-c859-jr93-m5j4) | Обновить typescript-eslint до 8.75.0 с исправленной версией minimatch 11.x. |
| `eslint → cross-spawn`, а также `glob → foreground-child → cross-spawn` | Риск относится к Windows и запуску команд с недоверенными аргументами. Приложение не передаёт входные данные API в CLI линтера или тестов. [GHSA-ghv9-86vm-4v8m](https://github.com/advisories/GHSA-ghv9-86vm-4v8m) · [GHSA-m6qr-m48x-3xhh](https://github.com/advisories/GHSA-m6qr-m48x-3xhh) · [GHSA-w3gc-668g-rf8f](https://github.com/advisories/GHSA-w3gc-668g-rf8f) | Обновить cross-spawn в совместимой ветке 7.x. |
| `@tailwindcss/vite → @tailwindcss/oxide → tar` | При разборе недоверенного архива возможны выход за каталог распаковки и исчерпание ресурсов. UI и API не распаковывают архивы через эту цепочку. [GHSA-mhqm-9wj8-w7r4](https://github.com/advisories/GHSA-mhqm-9wj8-w7r4) · [GHSA-7c32-79xj-j3jp](https://github.com/advisories/GHSA-7c32-79xj-j3jp) | Обновить согласованные версии Tailwind и Vite-плагина до 4.1.18, чтобы убрать tar из цепочки. |

### Предыдущие проверки

Production-аудит зафиксировал две записи high по пакетам `react-router` и `react-router-dom` на 7.9.1. Запись DOM агрегировала ту же цепочку. Прямую зависимость и транзитивный router обновили до 7.18.2. Промежуточная 7.14.1 оставляла предупреждения. Версия 7.18.2 закрыла также advisories, опубликованные для последующих версий. Повторный онлайн-аудит production вернул **0**. Полный npm-аудит вернул **16** записей в цепочках инструментов разработки (10 moderate, 3 high и 3 critical). Dev-сервер остаётся на loopback, инструменты сборки не копируются в Nginx. [Advisory Vitest](https://github.com/advisories/GHSA-82fw-gwwq-j7x9)

| High advisory в исходном production-аудите | Затронутые версии v7 | Первая исправленная версия v7 |
| --- | --- | --- |
| [GHSA-2w69-qvjg-hvjx](https://github.com/advisories/GHSA-2w69-qvjg-hvjx) | 7.0.0–7.11.0 | 7.12.0 |
| [GHSA-49rj-9fvp-4h2h](https://github.com/advisories/GHSA-49rj-9fvp-4h2h) | 7.0.0–7.14.1 | 7.15.0 |
| [GHSA-8646-j5j9-6r62](https://github.com/advisories/GHSA-8646-j5j9-6r62) | ≥7.7.0, <7.13.2 | 7.13.2 |
| [GHSA-8x6r-g9mw-2r78](https://github.com/advisories/GHSA-8x6r-g9mw-2r78) | ≥7.0.0, <7.15.0 | 7.15.0 |
| [GHSA-rxv8-25v2-qmq8](https://github.com/advisories/GHSA-rxv8-25v2-qmq8) | ≥7.0.0, <7.14.0 | 7.14.0 |
| [GHSA-chx6-hx7r-mcp5](https://github.com/advisories/GHSA-chx6-hx7r-mcp5) | ≥7.0.0, <7.18.0 | 7.18.0 |
| [GHSA-8v8x-cx79-35w7](https://github.com/advisories/GHSA-8v8x-cx79-35w7) | ≥7.0.0, <7.12.0 | 7.12.0 |

ProductPulse использует декларативный `BrowserRouter` и статические маршруты. Серверные обработчики React Router, SSR, RSC, route manifest и перенаправления из loaders/actions отсутствуют в архитектуре. Из цепочки advisories непосредственно релевантны проверки, затрагивающие клиентскую обработку путей. Версия 7.18.2 покрывает также [GHSA-qwww-vcr4-c8h2](https://github.com/advisories/GHSA-qwww-vcr4-c8h2), затрагивающий 7.12.0–7.18.1.

`pip-audit` проверил 43 Python-пакета и выявил CVE-2026-58203 в pydantic-settings 2.13.1. В requirements закреплена 2.14.2. Повторный опрос для этой версии вернул ноль advisories, а итоговый backend-прогон использовал новую версию. [Исправленная версия 2.14.2](https://pypi.org/project/pydantic-settings/2.14.2/)

Аудит закреплённого Python runtime этапа 12 вернул **0** известных advisories. Это проверка зависимостей приложения. Для Airflow, Nginx и ОС образов требуется отдельное сканирование после сборки.

Повторная проверка рабочего дерева 4 декабря 2026 года дала **0** в `npm audit --omit=dev`, **0** в `npm audit --include=dev` и **0** в `pip-audit` по `requirements-runtime.lock`. Результат npm отражает ответ реестра на дату проверки. Исторический результат полной проверки выше сохраняется для сопоставления.

Локальная проверка CORS вернула 200 с разрешающим заголовком для Vite и 400 без него для постороннего Origin. Некорректная дата вернула 422 без отражения исходного значения. В проверенных Git-кандидатах совпадений по маркерам закрытых ключей — 0.

## Публичное развёртывание

Локальный профиль рассчитан на синтетические данные. Для публичного запуска нужны отдельный read-only пользователь БД, секреты вне репозитория, TLS, лимиты ресурсоёмких запросов и определённые правила доступа к мониторингу и экспортам. До размещения с реальными данными также требуется устранить применимые advisories и определить требования к идентификации пользователей.
