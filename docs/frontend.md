# ProductPulse frontend

Локальный интерфейс ProductPulse использует React 19, TypeScript 5.9 в strict-режиме, Vite 7, React Router 7, TanStack Query 5, Tailwind CSS 4, Plotly.js, React-интеграцию Plotly и Lucide React. Версии закреплены в [package.json](../frontend/package.json) и lock-файле. Сборка и тесты выполнены на Node.js 24.11.1.

## Структура и данные

| Каталог | Ответственность |
| --- | --- |
| `frontend/src/app/` | Маршруты, провайдеры темы и QueryClient |
| `pages/` | Overview, аналитические отчёты, Data Quality и ETL History |
| `components/layout/` | Каркас, навигация, заголовок и переключатель темы |
| `components/charts/` | Лениво загружаемый Plotly, легенды и масштабирование при изменении ширины |
| `components/ui/` | KPI, панели, таблицы, состояния запросов, пагинация и экспорт |
| `features/filters/` | Черновик параметров, даты в английском ISO-формате и применение в URL |
| `hooks/`, `api/` | Кеш запросов, отмена, тайм-аут, ошибки и скачивание |
| `types/`, `utils/`, `styles/` | Схемы API, точное форматирование Decimal, токены и адаптивная разметка |

Overview показывает KPI продукта, монетизации и удержания, пять графиков и динамику только там, где API её определил. Диаграмма сегментов запрашивает серверную агрегацию `GET /api/v1/segments/summary` для полной выборки. Таблица сегментов остаётся постраничной. Остальные отчёты используют типизированные таблицы. Revenue содержит подраздел MRR & ARR. A/B Testing сообщает о будущем модуле без результатов.

Границы по умолчанию приходят из `/api/v1/filters`. Форма хранит черновик до **Apply filters** и отправляет только параметры текущего отчёта. URL сохраняет применённые фильтры. **Reset filters** возвращает границы набора. TanStack Query разделяет ключи по маршруту и параметрам, дедуплицирует запросы и отменяет устаревшие через `AbortSignal`. Отдельные графики имеют собственные состояния. Тайм-аут клиента составляет 30 секунд.

Типы генерируются из [снимка OpenAPI FastAPI](openapi.json). После изменения API выполните из корня PowerShell:

```powershell
curl.exe -f http://127.0.0.1:58000/openapi.json -o docs/openapi.json
npm --prefix frontend run api:types
```

Decimal форматируется из исходной строки. KPI округляют отображение денег до центов, таблицы сохраняют исходную точность с удалением незначащих нулей. Для геометрии графика Plotly получает числа, денежная подсказка MRR использует точные строки API. CSV и JSON скачиваются через backend с применёнными фильтрами. Пагинация сохраняется в экспорте, где её требует API.

## Windows без Docker

Требуются локальные PostgreSQL 18, Python 3.12 или 3.14, Node.js 24 и PowerShell. Для Playwright используется установленный Microsoft Edge. Из корня проекта подготовьте окружение и постоянный изолированный кластер. `init` выполняется один раз, PostgreSQL сам запрашивает пароль SCRAM. Кластер слушает только localhost на выделенном порту `55451` и хранится в игнорируемом каталоге `.demo-runtime/`.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-api.txt -r requirements-dataset.txt
.\scripts\demo-db.ps1 init
.\scripts\demo-db.ps1 start
$pgBin = Join-Path $env:ProgramFiles 'PostgreSQL/18/bin'
& (Join-Path $pgBin 'createdb.exe') -h 127.0.0.1 -p 55451 -U productpulse -W productpulse_demo
```

Если PostgreSQL установлен в другой каталог, задайте его в `$pgBin` и передайте `-PgBin $pgBin` командам `init` и `start`. Создание базы выполняется один раз. Если Medium отсутствует, создайте только Medium Clean.

```powershell
if (!(Test-Path data/raw/medium/clean/manifest.json)) {
    .\.venv\Scripts\python.exe -m synthetic --size medium --seed 42 --format parquet --mode clean --output data/raw/medium
}
$demoCredential = [pscredential]::new('productpulse', (Read-Host 'Demo PostgreSQL password' -AsSecureString))
$demoPassword = [uri]::EscapeDataString($demoCredential.GetNetworkCredential().Password)
$env:DATABASE_URL = "postgresql+psycopg://productpulse:${demoPassword}@127.0.0.1:55451/productpulse_demo"
Remove-Variable demoPassword,demoCredential
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m pipelines --source data/raw/medium/clean --format parquet
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 58000 --no-access-log
```

Пароль остаётся в окружении процесса. При последующих запусках используйте `demo-db.ps1 start`, снова задайте URL и запустите Uvicorn. Данные сохраняются. Повтор загрузки того же источника безопасен и возвращает `replayed`.

В другом PowerShell из корня проекта:

```powershell
$env:API_PROXY_TARGET = 'http://127.0.0.1:58000'
npm --prefix frontend ci
npm --prefix frontend run dev
```

Приложение откроется по `http://127.0.0.1:5173`. Vite направляет `/api` на указанный FastAPI. При прямом доступе задайте `VITE_API_BASE_URL` в локальном окружении frontend и добавьте происхождение в CORS backend. При обслуживании production-сборки настройте источник API и fallback на `index.html` для клиентских маршрутов.

Остановите процессы frontend и backend через Ctrl+C в их терминалах. Затем выполните `.\scripts\demo-db.ps1 stop`. Каталог с данными сохраняется.

## Проверки и скриншоты

```powershell
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend run test
npm --prefix frontend run build
npm --prefix frontend run e2e
```

Vitest и React Testing Library проверяют форматирование, фильтры, маршруты, тему, состояния, экспорт и отмену запроса. Playwright под Edge проверяет интерфейс и KPI на реальных FastAPI и PostgreSQL. Он сохраняет снимки в `docs/screenshots/` и проверяет отсутствие горизонтальной прокрутки страницы на заданных размерах. Широкие таблицы прокручиваются внутри панели. Цвета тем заданы CSS-переменными, Inter поставляется локально. Линии активных пользователей различаются цветом и штрихом.

Проверены viewport 1920×1080, 1440×900, 1366×768, 1024×768 и 390×844. Для основного и приглушённого текста на карточках коэффициенты контрастности составляют 16,71 и 6,28 в светлой теме, 9,59 и 6,75 в тёмной. Белый текст основной кнопки даёт 9,74 на бордовом фоне. Графики загружаются отдельно. Production-сборка предупреждает о размере блока Plotly около 1,05 МБ до gzip (364 КБ после gzip).

Итоговый прогон дал 9 тестов Vitest, 8 сценариев Playwright на Medium Clean и 64 backend-теста на PostgreSQL. Strict TypeScript, ESLint и production build прошли. Имена и содержимое CSV и JSON дополнительно проверены в браузере. Тестовые процессы использовали отдельный кластер PostgreSQL. Постоянная демонстрационная база создаётся по инструкции выше.

- [Overview, светлая тема](screenshots/overview-light.png)
- [Overview, тёмная тема](screenshots/overview-dark.png)
- [Data Quality](screenshots/data-quality.png)
- [ETL History](screenshots/etl-history.png)
- [Overview, 1366×768](screenshots/overview-1366.png)
- [Overview, мобильный viewport](screenshots/overview-mobile.png)

## Продуктовые дашборды

Маршруты активности, воронок, когорт, удержания, оттока, сегментов и привлечения используют общие компоненты фильтров, асинхронной загрузки, таблиц и Plotly. Сортировка относится к видимой странице, экспорт передаёт применённые фильтры и параметры пагинации в API. См. [описание экранов](dashboards.md).
