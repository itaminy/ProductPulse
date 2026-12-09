# Проверки ProductPulse

Тесты ограничений, Alembic, ETL, SQL и API работают с отдельными PostgreSQL-базами. Medium Clean требуется для контрольных метрик и E2E. Формулы проверяются на малых фикстурах и сопоставляются с Medium. Дубли, временные границы, пустая или недоступная база, поздние события, отмена запроса, повторный импорт и нулевые знаменатели имеют отдельные сценарии.

Добавлены проверки статуса при прерывании ETL, безопасного сообщения журнала ошибки, заключения Checkout Redesign и отсутствия запроса продуктовых фильтров на калькуляторе. Тест PNG изолирован в отдельном экземпляре Edge из-за ранее наблюдавшейся нестабильности при повторном создании контекста.

```powershell
python -m coverage run --source analytics,backend,pipelines,synthetic,database -m pytest -q
python -m coverage report
npm --prefix frontend run lint
npm --prefix frontend run typecheck
npm --prefix frontend run test -- --coverage
npm --prefix frontend run e2e
npm --prefix frontend run build
```

Переменные баз и запуск приложения описаны в [API](api.md) и [Frontend](frontend.md). SQL проверяется выходами запросов, Python coverage отражает исполняемые строки Python. Покрытие Vitest и результаты E2E измеряются отдельно.

Итоговый прогон с обновлённым pydantic-settings завершил 80 backend-тестов. Покрытие строк — 86,80% для analytics, backend, pipelines, synthetic и database. 15 тестов Vitest прошли с покрытием 40,93% строк и 79,14% веток. Генерируемые типы и тестовый код исключены из области frontend-покрытия.

29 E2E прошли на Medium. Два ключевых сценария — Overview с экспортом и смена фильтров с отменой запросов — повторены дважды на финальном API, результат 4 из 4. На Full отдельно подтверждены пустой результат корректного фильтра, переход к offset 100, CSV и JSON текущей страницы и PNG графика. TypeScript, ESLint и production build прошли. Лимит 731 день и обработка ошибок SQL сохранены, более длительный стендовый timeout Full применяется локально. [Визуальные результаты](performance.md#скриншоты)

## Проверки этапа 12

Локальный прогон 4 декабря 2026 года на Windows дал 83 успешных теста Pytest с PostgreSQL 18.6 и Python 3.14.0. Покрытие по пяти модулям, включая новые сценарии оркестрации и demo, составило 81% строк. Alembic прошёл `upgrade → check → downgrade → upgrade → check` на выделенной базе. Vitest дал 15 успешных тестов, Playwright в Edge — 1 на Small и 29 на Medium. ESLint, TypeScript и production build прошли.

В новой локальной базе Small загружено 74 030 строк по 16 таблицам. Повторный запуск получил `replayed`, контроль качества вернул ноль предупреждений. Проверены отклонение отсутствующего источника и выгрузка отчётов Activity, Churn, Cash, MRR и поздних периодов. Эти команды вызвали тот же CLI, который используют задачи DAG. После перезапуска локального процесса PostgreSQL сохранились 1 000 пользователей, 54 109 событий и по одному запуску со статусами `succeeded` и `replayed`.

Compose v2.40.3 разобрал основной профиль и объединённую конфигурацию с Airflow, `actionlint` проверил workflows. Для Linux x86-64 разрешился набор бинарных колёс CPython 3.12. Фактический запуск контейнеров, Airflow DAG и GitHub Actions остаётся открытой проверкой. [Матрица CI](ci_cd.md)

## Проверки этапа 13

На выделенных базах PostgreSQL повторно прошли 83 теста ProductPulse и цикл Alembic. Отдельно прошли 10 тестов GA4 на ручных фикстурах. Vitest дал 15 успешных тестов, Playwright в Edge — 1 на Small и 29 на Medium. ESLint, TypeScript и production build прошли. Сборка Vite предупреждает о размере чанка Plotly.

Двенадцать запросов GA4 локально разобраны в диалекте BigQuery. После первоначальной проверки ноутбука без CSV агрегированные результаты выгружены вручную из BigQuery Studio. Ноутбук выполнен на этих выгрузках. [Кейс GA4](../cases/ga4_ecommerce/README.md)

При стабилизации E2E трассировка показала, что каталог A/B оставался в состоянии `Loading report` на момент истечения пятисекундного ожидания элемента. Сценарии теперь подписываются на GET каталога до навигации и проверяют HTTP 200 и завершение тела ответа, затем проверяют заголовок и видимость каталога. Для ответа действует бюджет клиента 30 секунд с запасом на навигацию. Ожидание отрисовки и проверки данных остаются с прежними ограничениями.

## Финальная регрессия 9 декабря 2026 года

На новом изолированном PostgreSQL прошли 83 теста платформы и 11 тестов GA4. Alembic прошёл `upgrade head`, `check`, `downgrade base`, повторные `upgrade head` и `check`. Тесты сопоставили SQL и API для Activity, MRR, Revenue и Overview. Vitest прошёл 15 тестов. ESLint, TypeScript и production build прошли. Vite предупредил о размере чанка Plotly.

Для Playwright запустите API с Small Clean, затем переключите API на отдельную базу Medium Clean. Edge используется при локальном запуске, Chromium задан в workflow. Переменная `PRODUCTPULSE_E2E_SCREENSHOTS` направляет новые снимки в игнорируемый `frontend/test-results/screenshots/`. Первый прогон дал 1 успешный сценарий, второй 29. [Подготовка баз и запуск API](api.md) · [Пример запуска Small и Medium в E2E workflow](../.github/workflows/e2e.yml)

```powershell
$env:PRODUCTPULSE_E2E_SCREENSHOTS = '1'
# With FastAPI connected to Small Clean
npm --prefix frontend run e2e -- small.spec.ts
# With FastAPI connected to Medium Clean
npm --prefix frontend run e2e -- --grep-invert '@small'
```

Проверены манифесты Parquet для Small, Medium и Full. CLI задач Airflow подтвердил replay Small, 16 таблиц без предупреждений, выгрузку Activity, Churn, Cash, MRR и результатов проверки поздних событий. Локальный прогон GA4 сверил 12 CSV и воспроизвёл девять опубликованных PNG с идентичными SHA-256. Compose v2.40.3 проверил основной файл, host overlay и Airflow overlay. `actionlint` проверил четыре workflow. Для сборки и запуска контейнеров, выполнения DAG и удалённого CI требуется соответствующая среда.
