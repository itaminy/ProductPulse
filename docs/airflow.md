# Apache Airflow

В заключительной локальной проверке Docker Engine был недоступен. Проверены синтаксис DAG и команды, которые вызывают его задачи, на изолированном PostgreSQL. Повторный импорт сохранил 1 000 пользователей и 54 109 событий. Контроль 16 таблиц вернул ноль предупреждений, отчёты сформированы. Полный запуск Airflow с LocalExecutor, регистрация DAG и выполнение через планировщик требуют отдельного контейнерного прогона. Compose smoke в GitHub подтверждает запуск основного приложения.

Airflow 3.2.2 с LocalExecutor использует три долгоживущих процесса: API server, scheduler и DAG processor. PostgreSQL 16.13 хранит только метаданные Airflow. Продуктовая база PostgreSQL 18.7 живёт в другой сети и другом volume. Процессы Airflow запускают задачи через Airflow API и вызывают ProductPulse в отдельном Python 3.12 venv, поэтому граф зависимостей Airflow из официального образа и граф приложения обновляются независимо. [Компоненты Airflow 3.2.2](https://airflow.apache.org/docs/apache-airflow/3.2.2/howto/docker-compose/).

## Запуск и параметры

Добавьте в локальный `.env` переменные из `.env.airflow.example`. Сгенерируйте Fernet key и отдельные случайные JWT и API secrets штатными средствами, например выражениями Python `base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()` и `secrets.token_hex(32)`. URL метаданных использует контейнерный хост `airflow-db`. Для версии 3.2.2 используется SimpleAuthManager. UI слушает только loopback, логин `portfolio`, временный пароль доступен оператору в контейнере.

```powershell
docker compose -f compose.yaml -f compose.airflow.yaml --profile orchestration up -d --build
docker compose -f compose.yaml -f compose.airflow.yaml --profile orchestration exec airflow-api cat /opt/airflow/simple_auth_manager_passwords.json.generated
docker compose -f compose.yaml -f compose.airflow.yaml --profile orchestration exec airflow-scheduler airflow dags list
```

Откройте http://127.0.0.1:8081, снимите паузу с выбранного DAG и запустите его через **Trigger**. Для ingestion передайте `{"source":"small/clean","format":"parquet"}` после подготовки каталога в `data/raw`. Допускаются CSV и Parquet из манифеста. Источник монтируется только для чтения, а путь ограничен этим каталогом. Для reporting доступны `start`, `end` (включительно), `currency` и `format` (JSON/CSV). По умолчанию используются 2024–2025, USD и JSON.

Автоматические запуски по умолчанию отключены. При появлении регулярного источника задайте cron в UTC через `PRODUCTPULSE_INGEST_SCHEDULE`, `PRODUCTPULSE_QUALITY_SCHEDULE` или `PRODUCTPULSE_REPORT_SCHEDULE`, пересоздайте сервисы и снимите паузу. Например, `0 3 * * *` означает 03:00 UTC. `catchup=false`, максимум один активный запуск каждого DAG, две повторные попытки, задержка две минуты, timeout задачи два часа. Для регулярной поставки задайте стабильный путь и согласуйте публикацию манифеста с поставщиком.

```mermaid
flowchart LR
  A[Доступность источника] --> B[Манифест и SHA-256]
  B --> C[Миграции]
  C --> D[Существующий ETL]
  D --> E[Подтверждение commit]
  E --> F[Качество и карантин]
  F --> G[Отчёт о поздних периодах]
  G --> H[Итог в журнале]
```

```mermaid
flowchart LR
  A[ProductPulse PostgreSQL] --> B[Последний ETL и числа строк]
  B --> C[Ограничения, даты, платежи и возвраты]
  C --> D[Ошибки или предупреждения]
```

```mermaid
flowchart LR
  A[Готовность PostgreSQL] --> B[Снимок фактов]
  B --> C[Activity, Churn, Cash, MRR]
  C --> D[JSON или CSV в volume]
```

Записи `etl.quality`, `etl.quarantine` и `etl.runs` остаются источником результатов. Критические несоответствия прерывают задачу. Карантин и ожидаемые дубликаты дают предупреждения. Поздние периоды сохраняются в отчёт существующего запроса `late-impact`. Метрики читают текущие факты из согласованного снимка, а материализованные агрегаты не используются. XCom содержит идентификаторы, счётчики и пути. Отчёты хранятся в volume `airflow-reports` по пути `/opt/airflow/reports/<hash-dag-run>/`. Данные отчётов можно скачать с помощью `docker compose cp` из контейнера Airflow.

Для диагностики проверьте журналы `airflow-init`, `airflow-dag-processor` и `airflow-scheduler`, затем `airflow dags list-import-errors`. Только scheduler с LocalExecutor подключается к продуктовой базе и получает доступ к исходникам и volume отчётов. После завершения задачи скачайте отчёты из scheduler, используя путь из журнала задачи.

```powershell
New-Item -ItemType Directory .tmp-db -Force | Out-Null
docker compose -f compose.yaml -f compose.airflow.yaml --profile orchestration cp airflow-scheduler:/opt/airflow/reports ./.tmp-db/airflow-reports
```

Для проверки ingestion запустите DAG с Small дважды и сопоставьте статусы задач с `etl.runs`. Если Small уже был загружен сервисом demo, ожидайте `replayed` на обоих запусках. Укажите отсутствующий каталог в отдельном ручном запуске и проверьте, что ошибка возникает на проверке источника. Запустите задачи качества и отчётности, затем сверяйте записи журнала и выгруженные файлы. При работе с несколькими источниками используйте совместимые версии ключей. Отличающиеся синтетические размеры размещайте в изолированных проектах.
