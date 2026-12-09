# Аналитический слой

PostgreSQL рассчитывает метрики по фактам, принятым ETL. Python задаёт параметры, получает типизированные результаты и экспортирует CSV или JSON. Отчёты читают данные в транзакции `REPEATABLE READ READ ONLY`. Их можно вызывать из Python без CLI или Pandas.

## Запуск

В проектном окружении с зависимостями из `requirements-db.txt` задайте `DATABASE_URL` на выделенную базу с миграциями и загруженным набором. Пример после импорта Medium Clean.

```powershell
.\.venv\Scripts\python.exe -m analytics --metric activity --start 2025-12-01 --end 2025-12-31 --format csv
.\.venv\Scripts\python.exe -m analytics --metric funnel --funnel checkout --window-hours 168 --start 2025-10-01 --end 2025-11-30 --as-of 2026-01-01 --channel referral --country US
.\.venv\Scripts\python.exe -m analytics --metric retention --matrix month --split onboarding --start 2024-01-01 --end 2025-09-30 --as-of 2026-01-01
.\.venv\Scripts\python.exe -m analytics --metric mrr --start 2024-01-01 --end 2025-12-31 --grain month --currency USD --format json
.\.venv\Scripts\python.exe -m analytics.eda --output docs/analysis_report.md
```

| Режим `--metric` | Выход и специальные параметры |
| --- | --- |
| `activity` | Одна строка на день UTC. |
| `funnel` | Одна строка на шаг. `--funnel onboarding/tasks/checkout/activation`, `--window-hours`, `--funnel-mode strict/independent`. |
| `cohorts`, `retention` | Размеры и ячейки удержания. `--grain day/week/month`, `--matrix classic/week/month`, `--split none/channel/country/onboarding`. |
| `churn` | Одна строка с поведенческим, подписочным и денежным оттоком за диапазон. |
| `cash` | Денежные потоки, ARPU, ARPPU и качество платежей за диапазон. |
| `mrr` | Динамика и компоненты по `--grain`. |
| `channels`, `unit-economics` | Сравнение каналов или объединённый расчёт по выбранному сегменту. `--horizon` в сутках, по умолчанию 90. |
| `segments`, `segment-summary`, `rfm` | Снимок перед следующим днём после `--end`. `--start` не ограничивает исторические признаки этих трёх отчётов. |
| `late-impact` | Зависимые окна и когорты. `--run-id` ограничивает журнал одним ETL-запуском. `--window-hours` задаёт максимальное окно воронки. |

`--start` и `--end` включают календарные даты UTC. Голая дата `--as-of` означает 00:00 UTC, ISO-метка требует явного смещения. По умолчанию срез — начало дня после `--end`. Факты видимы при `recorded_at <= as_of`. Дни текущего среза и будущего считаются ненаблюдавшимися. Для непрерывного набора по умолчанию берутся границы успешных манифестов ETL. Явные `--observed-from` и `--observed-through` позволяют заданному диапазону отразить фактическое покрытие. Без манифеста нижняя граница считается неизвестной, верхняя ограничена срезом. Разрывы внутри нескольких загрузок автоматически не определяются.

В каждом пользовательском отчёте `--channel` фильтрует код канала регистрации, а `--country` — код страны из первого видимого события `signup_completed`. Экспорт поддерживает `--output`. В JSON Decimal передаётся строкой для сохранения точности, даты имеют ISO-формат, отсутствие данных — `null`. CSV использует пустую ячейку для отсутствия данных и JSON-массив в ячейке для списков дат. `--explain` возвращает полный план PostgreSQL в JSON.

## Python

```python
import os
from datetime import date
from analytics import Analytics, Scope
from analytics.finance import MRR

scope = Scope(date(2025, 10, 1), date(2025, 12, 31), currency="USD")
with Analytics(os.environ["DATABASE_URL"]).snapshot() as connection:
    periods = MRR.run(connection, scope)
```

Модули `activity`, `funnels`, `cohorts`, `retention`, `churn`, `finance`, `acquisition`, `segmentation` и `recalculation` определяют типы строк и запросы. `reports` связывает их с аргументами CLI. `eda` воспроизводит аналитический отчёт. Для интеграционных тестов задайте `TEST_ANALYTICS_DATABASE_URL` на отдельную пустую базу с миграциями. Ручная фикстура загружается в транзакции с откатом.

## Поздние события

Факты считаются при каждом запросе. После импорта поздней строки повторный запрос с новым `--as-of` автоматически включает её по времени события. Для воспроизведения старого среза используйте исходный `--as-of` и ту же версию набора. Сохранённых агрегатов и фонового обновления нет.

Отчёт `late-impact` читает дневные записи `etl.affected_periods`. Для дня D он показывает диапазоны до D+6 для WAU и D+29 для MAU, возможные даты входа воронки от D минус её окно до D и регистрационные когорты пользователей дня. В ETL хранится дневной журнал, поэтому список когорт консервативный. Фильтры страны и канала ограничивают список когорт, а счётчик журнала остаётся общим для запуска. Изменение даты последней активности может влиять и на последующие снимки сегментов и оттока. Запрос отдельного зависимого дня использует историю и сверяется с полным диапазоном в тесте.

[Методология](metrics.md) · [SQL и профилирование](sql_queries.md) · [Воспроизводимый кейс Medium](analysis_report.md)
