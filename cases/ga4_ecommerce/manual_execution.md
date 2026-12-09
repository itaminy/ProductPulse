# GA4 Ecommerce — ручной запуск в BigQuery Studio

Рабочий проект — **`productpulse-516712`**, режим — **BigQuery Sandbox без подключённого биллинга**, регион обработки — **`US`**, диалект — **GoogleSQL**. Все 12 блоков самостоятельны. Копируйте весь блок одного запроса в отдельную вкладку, включая `CREATE TEMP FUNCTION`, если он есть. Источник и даты уже указаны. [BigQuery Studio для ProductPulse](https://console.cloud.google.com/bigquery?project=productpulse-516712) · [Режим Sandbox](https://cloud.google.com/bigquery/docs/sandbox)

## Подготовка и проверка объёма

Пути в этом документе относятся к сохранённому срезу 2026-12-04. Для нового прогона выберите отдельный каталог выгрузки и передайте его в команду проверки и в `GA4_EXPORT_DIR`. Сохранённые CSV и манифест среза оставьте на месте.

1. Откройте BigQuery Studio в браузерной сессии, в которой прошли проверочные запросы. Проверьте выбранный проект и режим Sandbox. В настройках каждой вкладки запроса выберите обработку в `US`, если регион не определился автоматически. Оставьте временную таблицу результатов по умолчанию.
2. Создайте папку для результатов из корня ProductPulse:

   ```powershell
   New-Item -ItemType Directory cases/ga4_ecommerce/exports/2026-12-04 -Force | Out-Null
   ```

3. **Сначала соберите оценки всех 12 запросов.** Вставьте SQL-блок, дождитесь результата валидатора BigQuery Studio и перепишите оценку сканирования. До этого кнопку **Run** не нажимайте. Переведите оценки в байты по показанным единицам и округлите вверх, учитывая точность отображения. **179,02 МБ** относятся к предыдущему проверочному агрегату. Если валидатор возвращает ошибку, HTTP 403 или не показывает оценку, оставьте запрос без запуска.
4. **Посчитайте два итога.** Сложите оценки сканирования и отдельно сложите потолки `maximum_bytes_billed`. При выборе потолка учитывайте округление и минимальный объём на запрос и таблицу. По формуле локального раннера прибавьте к оценке 10% с округлением вверх, затем 16 МиБ для запроса № 1 или 1 ГиБ для запросов № 2–12. Округлите итог вверх до целого МиБ. Один МиБ — 1 048 576 байт, один ГиБ — 1 073 741 824 байта. Это лимит, а оценку обработки записывают отдельно.
5. Сверьте **сумму потолков** с подтверждённым остатком квоты Sandbox с учётом уже выполненных запросов и другой нагрузки в применимой квоте. Если оставшийся объём нельзя подтвердить или он меньше суммы потолков, отложите запуск. В каждой вкладке откройте **Edit → Query settings → Advanced options → Maximum bytes billed**, введите потолок целым числом байтов и нажмите **Save**.
6. **Перед каждым Run** проверьте проект, регион, SQL и оценку валидатора. Убедитесь, что сохранён лимит текущего запроса и его хватает при актуальной оценке, а остаток квоты покрывает текущий и остальные запланированные лимиты. Запускайте по порядку. После № 1–3 сверяйте покрытие дат, исходный объём и наличие событий воронки, прежде чем запускать № 4–12. При расхождении или ошибке лимита пересмотрите план до повторного запуска.
7. После успешного Run запишите ID задания, число строк, обработанные и тарифицируемые байты из сведений о задании, если они доступны. В **Results → Save results → CSV (local file)** сохраните весь результат с заголовком. Если браузер скачал файл сразу, переместите его в указанный ниже каталог и переименуйте. Сверьте число строк с итогом задания. Если Studio подтвердила ноль строк и не предлагает скачать пустой результат, создайте CSV только со строкой заголовков из соответствующего раздела. Оставьте значения NULL пустыми.

[Валидатор и лимит байтов](https://cloud.google.com/bigquery/docs/best-practices-costs) · [Правила округления и минимумы BigQuery](https://cloud.google.com/bigquery/pricing) · [Сохранение результатов запроса](https://cloud.google.com/bigquery/docs/exporting-data#console)

## Журнал запуска

| № | CSV | Оценка, байт | Лимит, байт | Job ID | Строк | Обработано, байт | Тарифицируется, байт |
| ---: | --- | ---: | ---: | --- | ---: | ---: | ---: |
| 1 | `inventory.csv` | | | | | | |
| 2 | `quality.csv` | | | | | | |
| 3 | `distribution.csv` | | | | | | |
| 4 | `activity.csv` | | | | | | |
| 5 | `funnel.csv` | | | | | | |
| 6 | `retention.csv` | | | | | | |
| 7 | `revenue.csv` | | | | | | |
| 8 | `products.csv` | | | | | | |
| 9 | `segments.csv` | | | | | | |
| 10 | `session_channels.csv` | | | | | | |
| 11 | `buyer_segments.csv` | | | | | | |
| 12 | `order_values.csv` | | | | | | |
| | **Сумма** | | | | | | |

## 1. Инвентаризация таблиц

Показывает имена и время создания дневных таблиц GA4. Должны присутствовать все 92 суффикса от `events_20201101` до `events_20210131`.

- **CSV** — `inventory.csv`.
- **Путь от корня проекта** — `cases/ga4_ecommerce/exports/2026-12-04/inventory.csv`.
- **Столбцы в порядке выдачи** — `table_name`, `creation_time`.

```sql
SELECT table_name, creation_time
FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.INFORMATION_SCHEMA.TABLES`
WHERE REGEXP_CONTAINS(table_name, r'^events_[0-9]{8}$')
ORDER BY table_name;
```

## 2. Контроль качества источника

Возвращает одну строку с объёмом, периодом, пользователями и сессиями, пропусками, коллизиями сигнатур событий и аномалиями покупок. Сопоставьте `events`, `first_day` и `last_day` с подтверждёнными 4 295 584 событиями и периодом 2020-11-01–2021-01-31. Коллизия сигнатуры сама по себе не доказывает дублирование.

- **CSV** — `quality.csv`.
- **Путь от корня проекта** — `cases/ga4_ecommerce/exports/2026-12-04/quality.csv`.
- **Столбцы в порядке выдачи** — `events`, `users`, `login_ids`, `sessions`, `populated_tables`, `first_day`, `last_day`, `observed_days`, `first_utc`, `last_utc`, `date_mismatches`, `missing_timestamp`, `missing_user`, `unusable_session_key`, `repeated_session_key`, `conflicting_session_key`, `missing_device`, `missing_country`, `missing_first_user_attribution`, `events_without_session_attribution_params`, `purchase_events`, `missing_transaction`, `missing_currency`, `missing_local_revenue`, `missing_usd_revenue`, `negative_purchase`, `purchase_without_items`, `event_signature_collisions`, `repeated_transaction_ids`, `transaction_owner_anomalies`, `transaction_amount_conflicts`.

```sql
CREATE TEMP FUNCTION observed(value STRING) AS (
  IF(LOWER(TRIM(value)) IN ('', '<other>', '(not set)', 'null'), NULL, TRIM(value))
);

WITH source AS (
  SELECT
    _TABLE_SUFFIX AS suffix, SAFE.PARSE_DATE('%Y%m%d', event_date) AS day,
    event_timestamp AS ts, event_name AS name, event_bundle_sequence_id AS bundle,
    observed(user_pseudo_id) AS uid, observed(user_id) AS login_id,
    observed(device.category) AS device, observed(geo.country) AS country,
    observed(traffic_source.source) AS source, observed(traffic_source.medium) AS medium,
    observed(traffic_source.name) AS campaign,
    observed(ecommerce.transaction_id) AS transaction_id,
    SAFE_CAST(ecommerce.purchase_revenue_in_usd AS NUMERIC) AS amount_usd,
    SAFE_CAST(ecommerce.purchase_revenue AS NUMERIC) AS local_amount,
    items,
    (SELECT AS STRUCT
      COUNTIF(key = 'ga_session_id') AS sid_keys,
      COUNT(DISTINCT IF(key = 'ga_session_id', value.int_value, NULL)) AS sid_values,
      MAX(IF(key = 'ga_session_id', value.int_value, NULL)) AS sid,
      IF(COUNT(DISTINCT IF(key = 'currency', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'currency', observed(value.string_value), NULL)), NULL) AS currency,
      IF(COUNT(DISTINCT IF(key = 'source', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'source', observed(value.string_value), NULL)), NULL) AS session_source,
      IF(COUNT(DISTINCT IF(key = 'medium', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'medium', observed(value.string_value), NULL)), NULL) AS session_medium,
      IF(COUNT(DISTINCT IF(key = 'campaign', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'campaign', observed(value.string_value), NULL)), NULL) AS session_campaign
      FROM UNNEST(event_params)) AS params
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
),
events AS (
  SELECT
    suffix, day, ts, name, bundle, uid, login_id, device, country, raw.source AS source, medium, campaign,
    transaction_id, amount_usd, local_amount, items,
    IF(params.sid_values = 1 AND params.sid > 0, params.sid, NULL) AS sid,
    params.sid_keys, params.sid_values, params.currency,
    params.session_source, params.session_medium, params.session_campaign
  FROM source AS raw
),
facts AS (
  SELECT
    day, ts, name, uid, sid, device, country, source, medium, campaign,
    transaction_id, amount_usd, items, session_source, session_medium, session_campaign
  FROM events
  WHERE day BETWEEN DATE '2020-11-01' AND DATE '2021-01-31'
)


, fingerprints AS (
  SELECT COUNT(*) AS n
  FROM events
  WHERE uid IS NOT NULL AND ts IS NOT NULL
  GROUP BY suffix, uid, sid, ts, name, bundle, transaction_id
),
transaction_audit AS (
  SELECT transaction_id, COUNT(*) AS n, COUNT(DISTINCT uid) AS owners,
    COUNT(DISTINCT amount_usd) AS amounts
  FROM events
  WHERE name = 'purchase' AND transaction_id IS NOT NULL
  GROUP BY transaction_id
)
SELECT COUNT(*) AS events, COUNT(DISTINCT uid) AS users, COUNT(DISTINCT login_id) AS login_ids,
  COUNT(DISTINCT IF(uid IS NOT NULL AND sid IS NOT NULL, TO_JSON_STRING(STRUCT(uid, sid)), NULL)) AS sessions,
  COUNT(DISTINCT suffix) AS populated_tables, MIN(day) AS first_day, MAX(day) AS last_day,
  COUNT(DISTINCT day) AS observed_days,
  TIMESTAMP_MICROS(MIN(ts)) AS first_utc, TIMESTAMP_MICROS(MAX(ts)) AS last_utc,
  COUNTIF(day IS NULL OR FORMAT_DATE('%Y%m%d', day) != suffix) AS date_mismatches,
  COUNTIF(ts IS NULL) AS missing_timestamp, COUNTIF(uid IS NULL) AS missing_user,
  COUNTIF(uid IS NULL OR sid IS NULL) AS unusable_session_key,
  COUNTIF(sid_keys > 1) AS repeated_session_key, COUNTIF(sid_values > 1) AS conflicting_session_key,
  COUNTIF(device IS NULL) AS missing_device, COUNTIF(country IS NULL) AS missing_country,
  COUNTIF(source IS NULL OR medium IS NULL) AS missing_first_user_attribution,
  COUNTIF(session_source IS NULL AND session_medium IS NULL AND session_campaign IS NULL)
    AS events_without_session_attribution_params,
  COUNTIF(name = 'purchase') AS purchase_events,
  COUNTIF(name = 'purchase' AND transaction_id IS NULL) AS missing_transaction,
  COUNTIF(name = 'purchase' AND currency IS NULL) AS missing_currency,
  COUNTIF(name = 'purchase' AND local_amount IS NULL) AS missing_local_revenue,
  COUNTIF(name = 'purchase' AND amount_usd IS NULL) AS missing_usd_revenue,
  COUNTIF(name = 'purchase' AND (amount_usd < 0 OR local_amount < 0)) AS negative_purchase,
  COUNTIF(name = 'purchase' AND COALESCE(ARRAY_LENGTH(items), 0) = 0) AS purchase_without_items,
  (SELECT COALESCE(SUM(n - 1), 0) FROM fingerprints) AS event_signature_collisions,
  (SELECT COUNTIF(n > 1) FROM transaction_audit) AS repeated_transaction_ids,
  (SELECT COUNTIF(owners != 1) FROM transaction_audit) AS transaction_owner_anomalies,
  (SELECT COUNTIF(amounts > 1) FROM transaction_audit) AS transaction_amount_conflicts
FROM events;
```

## 3. Распределения событий и атрибутов

Считает события, пользователей и сессии по типам событий, устройствам, странам, атрибуции и валютам покупок. Проверьте, что при `dimension = event` есть `view_item`, `add_to_cart`, `begin_checkout` и `purchase` с ненулевым числом событий.

- **CSV** — `distribution.csv`.
- **Путь от корня проекта** — `cases/ga4_ecommerce/exports/2026-12-04/distribution.csv`.
- **Столбцы в порядке выдачи** — `dimension`, `label`, `events`, `users`, `sessions`.

```sql
CREATE TEMP FUNCTION observed(value STRING) AS (
  IF(LOWER(TRIM(value)) IN ('', '<other>', '(not set)', 'null'), NULL, TRIM(value))
);

WITH source AS (
  SELECT
    _TABLE_SUFFIX AS suffix, SAFE.PARSE_DATE('%Y%m%d', event_date) AS day,
    event_timestamp AS ts, event_name AS name, event_bundle_sequence_id AS bundle,
    observed(user_pseudo_id) AS uid, observed(user_id) AS login_id,
    observed(device.category) AS device, observed(geo.country) AS country,
    observed(traffic_source.source) AS source, observed(traffic_source.medium) AS medium,
    observed(traffic_source.name) AS campaign,
    observed(ecommerce.transaction_id) AS transaction_id,
    SAFE_CAST(ecommerce.purchase_revenue_in_usd AS NUMERIC) AS amount_usd,
    SAFE_CAST(ecommerce.purchase_revenue AS NUMERIC) AS local_amount,
    items,
    (SELECT AS STRUCT
      COUNTIF(key = 'ga_session_id') AS sid_keys,
      COUNT(DISTINCT IF(key = 'ga_session_id', value.int_value, NULL)) AS sid_values,
      MAX(IF(key = 'ga_session_id', value.int_value, NULL)) AS sid,
      IF(COUNT(DISTINCT IF(key = 'currency', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'currency', observed(value.string_value), NULL)), NULL) AS currency,
      IF(COUNT(DISTINCT IF(key = 'source', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'source', observed(value.string_value), NULL)), NULL) AS session_source,
      IF(COUNT(DISTINCT IF(key = 'medium', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'medium', observed(value.string_value), NULL)), NULL) AS session_medium,
      IF(COUNT(DISTINCT IF(key = 'campaign', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'campaign', observed(value.string_value), NULL)), NULL) AS session_campaign
      FROM UNNEST(event_params)) AS params
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
),
events AS (
  SELECT
    suffix, day, ts, name, bundle, uid, login_id, device, country, raw.source AS source, medium, campaign,
    transaction_id, amount_usd, local_amount, items,
    IF(params.sid_values = 1 AND params.sid > 0, params.sid, NULL) AS sid,
    params.sid_keys, params.sid_values, params.currency,
    params.session_source, params.session_medium, params.session_campaign
  FROM source AS raw
),
facts AS (
  SELECT
    day, ts, name, uid, sid, device, country, source, medium, campaign,
    transaction_id, amount_usd, items, session_source, session_medium, session_campaign
  FROM events
  WHERE day BETWEEN DATE '2020-11-01' AND DATE '2021-01-31'
)


SELECT d.dimension, d.label, COUNT(*) AS events,
  COUNT(DISTINCT e.uid) AS users,
  COUNT(DISTINCT IF(e.uid IS NOT NULL AND e.sid IS NOT NULL, TO_JSON_STRING(STRUCT(e.uid, e.sid)), NULL))
    AS sessions
FROM events AS e
CROSS JOIN UNNEST(ARRAY<STRUCT<dimension STRING, label STRING>>[
  ('event', e.name),
  ('device', e.device), ('country', e.country), ('first_user_source', e.source),
  ('first_user_medium', e.medium), ('first_user_campaign', e.campaign),
  ('observed_session_source', e.session_source), ('observed_session_medium', e.session_medium),
  ('observed_session_campaign', e.session_campaign)
]) AS d
GROUP BY d.dimension, d.label
UNION ALL
SELECT 'purchase_currency', e.currency, COUNT(*), COUNT(DISTINCT e.uid),
  COUNT(DISTINCT IF(e.uid IS NOT NULL AND e.sid IS NOT NULL, TO_JSON_STRING(STRUCT(e.uid, e.sid)), NULL))
FROM events AS e
WHERE e.name = 'purchase'
GROUP BY e.currency
ORDER BY dimension, events DESC, label;
```

## 4. Дневная активность

Возвращает 92 календарных дня, DAU, скользящие WAU и MAU, stickiness, события, сессии и разбивку на впервые наблюдаемых и вернувшихся пользователей. Незрелые окна WAU/MAU остаются пустыми.

- **CSV** — `activity.csv`.
- **Путь от корня проекта** — `cases/ga4_ecommerce/exports/2026-12-04/activity.csv`.
- **Столбцы в порядке выдачи** — `day`, `dau`, `wau`, `mau`, `stickiness`, `first_observed_users`, `returning_users`, `events`, `sessions`, `events_per_user`, `events_per_session`.

```sql
CREATE TEMP FUNCTION observed(value STRING) AS (
  IF(LOWER(TRIM(value)) IN ('', '<other>', '(not set)', 'null'), NULL, TRIM(value))
);

WITH source AS (
  SELECT
    _TABLE_SUFFIX AS suffix, SAFE.PARSE_DATE('%Y%m%d', event_date) AS day,
    event_timestamp AS ts, event_name AS name, event_bundle_sequence_id AS bundle,
    observed(user_pseudo_id) AS uid, observed(user_id) AS login_id,
    observed(device.category) AS device, observed(geo.country) AS country,
    observed(traffic_source.source) AS source, observed(traffic_source.medium) AS medium,
    observed(traffic_source.name) AS campaign,
    observed(ecommerce.transaction_id) AS transaction_id,
    SAFE_CAST(ecommerce.purchase_revenue_in_usd AS NUMERIC) AS amount_usd,
    SAFE_CAST(ecommerce.purchase_revenue AS NUMERIC) AS local_amount,
    items,
    (SELECT AS STRUCT
      COUNTIF(key = 'ga_session_id') AS sid_keys,
      COUNT(DISTINCT IF(key = 'ga_session_id', value.int_value, NULL)) AS sid_values,
      MAX(IF(key = 'ga_session_id', value.int_value, NULL)) AS sid,
      IF(COUNT(DISTINCT IF(key = 'currency', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'currency', observed(value.string_value), NULL)), NULL) AS currency,
      IF(COUNT(DISTINCT IF(key = 'source', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'source', observed(value.string_value), NULL)), NULL) AS session_source,
      IF(COUNT(DISTINCT IF(key = 'medium', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'medium', observed(value.string_value), NULL)), NULL) AS session_medium,
      IF(COUNT(DISTINCT IF(key = 'campaign', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'campaign', observed(value.string_value), NULL)), NULL) AS session_campaign
      FROM UNNEST(event_params)) AS params
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
),
events AS (
  SELECT
    suffix, day, ts, name, bundle, uid, login_id, device, country, raw.source AS source, medium, campaign,
    transaction_id, amount_usd, local_amount, items,
    IF(params.sid_values = 1 AND params.sid > 0, params.sid, NULL) AS sid,
    params.sid_keys, params.sid_values, params.currency,
    params.session_source, params.session_medium, params.session_campaign
  FROM source AS raw
),
facts AS (
  SELECT
    day, ts, name, uid, sid, device, country, source, medium, campaign,
    transaction_id, amount_usd, items, session_source, session_medium, session_campaign
  FROM events
  WHERE day BETWEEN DATE '2020-11-01' AND DATE '2021-01-31'
)


, by_user_day AS (
  SELECT day, uid, MIN(day) OVER (PARTITION BY uid) AS first_day
  FROM facts
  WHERE uid IS NOT NULL
  GROUP BY day, uid
),
rolling AS (
  SELECT report_day AS day, COUNT(DISTINCT IF(day = report_day, uid, NULL)) AS dau,
    COUNT(DISTINCT IF(day >= DATE_SUB(report_day, INTERVAL 6 DAY), uid, NULL)) AS wau,
    COUNT(DISTINCT uid) AS mau,
    COUNTIF(day = report_day AND first_day = day) AS first_observed_users
  FROM by_user_day
  CROSS JOIN UNNEST(GENERATE_DATE_ARRAY(day, LEAST(DATE '2021-01-31', DATE_ADD(day, INTERVAL 29 DAY)))) AS report_day
  GROUP BY report_day
),
traffic AS (
  SELECT day, COUNT(*) AS events, COUNTIF(uid IS NOT NULL) AS identified_events,
    COUNTIF(uid IS NOT NULL AND sid IS NOT NULL) AS session_events,
    COUNT(DISTINCT IF(uid IS NOT NULL AND sid IS NOT NULL, TO_JSON_STRING(STRUCT(uid, sid)), NULL)) AS sessions
  FROM facts
  GROUP BY day
)
SELECT day, COALESCE(dau, 0) AS dau,
  IF(day >= DATE '2020-11-07', COALESCE(wau, 0), NULL) AS wau,
  IF(day >= DATE '2020-11-30', COALESCE(mau, 0), NULL) AS mau,
  IF(day >= DATE '2020-11-30', SAFE_DIVIDE(COALESCE(dau, 0), mau), NULL) AS stickiness,
  COALESCE(first_observed_users, 0) AS first_observed_users,
  COALESCE(dau - first_observed_users, 0) AS returning_users,
  COALESCE(events, 0) AS events, COALESCE(sessions, 0) AS sessions,
  SAFE_DIVIDE(identified_events, dau) AS events_per_user,
  SAFE_DIVIDE(session_events, sessions) AS events_per_session
FROM UNNEST(GENERATE_DATE_ARRAY(DATE '2020-11-01', DATE '2021-01-31')) AS day
LEFT JOIN rolling USING (day)
LEFT JOIN traffic USING (day)
ORDER BY day;
```

## 5. Последовательная воронка за 30 минут

Считает прохождение шагов и потери для всех подходящих сессий, по устройствам и каналам первого привлечения. Строки `dimension = all` представляют общую воронку.

- **CSV** — `funnel.csv`.
- **Путь от корня проекта** — `cases/ga4_ecommerce/exports/2026-12-04/funnel.csv`.
- **Столбцы в порядке выдачи** — `dimension`, `label`, `stage_order`, `stage`, `sessions`, `step_conversion`, `overall_conversion`, `lost_sessions`, `relative_loss`.

```sql
CREATE TEMP FUNCTION observed(value STRING) AS (
  IF(LOWER(TRIM(value)) IN ('', '<other>', '(not set)', 'null'), NULL, TRIM(value))
);

WITH source AS (
  SELECT
    _TABLE_SUFFIX AS suffix, SAFE.PARSE_DATE('%Y%m%d', event_date) AS day,
    event_timestamp AS ts, event_name AS name, event_bundle_sequence_id AS bundle,
    observed(user_pseudo_id) AS uid, observed(user_id) AS login_id,
    observed(device.category) AS device, observed(geo.country) AS country,
    observed(traffic_source.source) AS source, observed(traffic_source.medium) AS medium,
    observed(traffic_source.name) AS campaign,
    observed(ecommerce.transaction_id) AS transaction_id,
    SAFE_CAST(ecommerce.purchase_revenue_in_usd AS NUMERIC) AS amount_usd,
    SAFE_CAST(ecommerce.purchase_revenue AS NUMERIC) AS local_amount,
    items,
    (SELECT AS STRUCT
      COUNTIF(key = 'ga_session_id') AS sid_keys,
      COUNT(DISTINCT IF(key = 'ga_session_id', value.int_value, NULL)) AS sid_values,
      MAX(IF(key = 'ga_session_id', value.int_value, NULL)) AS sid,
      IF(COUNT(DISTINCT IF(key = 'currency', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'currency', observed(value.string_value), NULL)), NULL) AS currency,
      IF(COUNT(DISTINCT IF(key = 'source', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'source', observed(value.string_value), NULL)), NULL) AS session_source,
      IF(COUNT(DISTINCT IF(key = 'medium', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'medium', observed(value.string_value), NULL)), NULL) AS session_medium,
      IF(COUNT(DISTINCT IF(key = 'campaign', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'campaign', observed(value.string_value), NULL)), NULL) AS session_campaign
      FROM UNNEST(event_params)) AS params
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
),
events AS (
  SELECT
    suffix, day, ts, name, bundle, uid, login_id, device, country, raw.source AS source, medium, campaign,
    transaction_id, amount_usd, local_amount, items,
    IF(params.sid_values = 1 AND params.sid > 0, params.sid, NULL) AS sid,
    params.sid_keys, params.sid_values, params.currency,
    params.session_source, params.session_medium, params.session_campaign
  FROM source AS raw
),
facts AS (
  SELECT
    day, ts, name, uid, sid, device, country, source, medium, campaign,
    transaction_id, amount_usd, items, session_source, session_medium, session_campaign
  FROM events
  WHERE day BETWEEN DATE '2020-11-01' AND DATE '2021-01-31'
)


, steps AS (
  SELECT uid, sid, day, ts, name, device, source, medium
  FROM facts
  WHERE uid IS NOT NULL AND sid IS NOT NULL AND ts IS NOT NULL
    AND name IN ('view_item', 'add_to_cart', 'begin_checkout', 'purchase')
),
entries AS (
  SELECT uid, sid, ts AS entry_ts, IF(COUNT(DISTINCT device) = 1, MAX(device), NULL) AS device,
    IF(COUNT(DISTINCT TO_JSON_STRING(STRUCT(source, medium))) = 1,
       ANY_VALUE(STRUCT(source, medium)),
       STRUCT(CAST(NULL AS STRING) AS source, CAST(NULL AS STRING) AS medium)) AS channel
  FROM steps
  WHERE name = 'view_item'
  GROUP BY uid, sid, ts
  HAVING MAX(day) < DATE '2021-01-31'
  QUALIFY ts = MIN(ts) OVER (PARTITION BY uid, sid)
),
sequences AS (
  SELECT e.uid, e.sid, e.device, e.channel.source AS source, e.channel.medium AS medium,
    ARRAY_AGG(IF(s.name = 'add_to_cart', s.ts, NULL) IGNORE NULLS) AS carts,
    ARRAY_AGG(IF(s.name = 'begin_checkout', s.ts, NULL) IGNORE NULLS) AS checkouts,
    ARRAY_AGG(IF(s.name = 'purchase', s.ts, NULL) IGNORE NULLS) AS purchases
  FROM entries e
  LEFT JOIN steps s ON e.uid = s.uid AND e.sid = s.sid AND s.ts > e.entry_ts
    AND s.ts <= e.entry_ts + 1800000000
  GROUP BY e.uid, e.sid, e.device, e.channel.source, e.channel.medium
),
cart AS (
  SELECT device, source, medium, checkouts, purchases, (SELECT MIN(ts) FROM UNNEST(carts) AS ts) AS cart_ts
  FROM sequences
),
checkout AS (
  SELECT device, source, medium, purchases, cart_ts,
    (SELECT MIN(ts) FROM UNNEST(checkouts) AS ts WHERE ts > cart_ts) AS checkout_ts
  FROM cart
),
completed AS (
  SELECT device, source, medium, cart_ts IS NOT NULL AS added, checkout_ts IS NOT NULL AS started,
    EXISTS(SELECT 1 FROM UNNEST(purchases) AS ts WHERE ts > checkout_ts) AS purchased
  FROM checkout
),
counts AS (
  SELECT 'all' AS dimension, 'All sessions' AS label,
    [COUNT(*), COUNTIF(added), COUNTIF(started), COUNTIF(purchased)] AS stages
  FROM completed
  UNION ALL
  SELECT d.dimension, d.label, [COUNT(*), COUNTIF(c.added), COUNTIF(c.started), COUNTIF(c.purchased)] AS stages
  FROM completed AS c
  CROSS JOIN UNNEST(ARRAY<STRUCT<dimension STRING, label STRING>>[
    ('device', c.device),
    ('first_user_channel', TO_JSON_STRING(STRUCT(c.source, c.medium)))]) AS d
  GROUP BY d.dimension, d.label
)
SELECT dimension, label, position + 1 AS stage_order, stage, stages[OFFSET(position)] AS sessions,
  SAFE_DIVIDE(stages[OFFSET(position)], stages[SAFE_OFFSET(position - 1)]) AS step_conversion,
  SAFE_DIVIDE(stages[OFFSET(position)], stages[OFFSET(0)]) AS overall_conversion,
  stages[SAFE_OFFSET(position - 1)] - stages[OFFSET(position)] AS lost_sessions,
  SAFE_DIVIDE(stages[SAFE_OFFSET(position - 1)] - stages[OFFSET(position)],
    stages[SAFE_OFFSET(position - 1)]) AS relative_loss
FROM counts
CROSS JOIN UNNEST(['view_item', 'add_to_cart', 'begin_checkout', 'purchase']) AS stage WITH OFFSET AS position
ORDER BY dimension, label, stage_order;
```

## 6. Дневные и недельные когорты удержания

Возвращает размеры когорт, признаки неполного набора и зрелости, количество вернувшихся и удержание на D1, D7, D14 и D30. Для незрелых когорт числитель и доля остаются пустыми.

- **CSV** — `retention.csv`.
- **Путь от корня проекта** — `cases/ga4_ecommerce/exports/2026-12-04/retention.csv`.
- **Столбцы в порядке выдачи** — `grain`, `cohort`, `horizon`, `cohort_users`, `partial_enrollment`, `mature`, `retained`, `retention`.

```sql
CREATE TEMP FUNCTION observed(value STRING) AS (
  IF(LOWER(TRIM(value)) IN ('', '<other>', '(not set)', 'null'), NULL, TRIM(value))
);

WITH source AS (
  SELECT
    _TABLE_SUFFIX AS suffix, SAFE.PARSE_DATE('%Y%m%d', event_date) AS day,
    event_timestamp AS ts, event_name AS name, event_bundle_sequence_id AS bundle,
    observed(user_pseudo_id) AS uid, observed(user_id) AS login_id,
    observed(device.category) AS device, observed(geo.country) AS country,
    observed(traffic_source.source) AS source, observed(traffic_source.medium) AS medium,
    observed(traffic_source.name) AS campaign,
    observed(ecommerce.transaction_id) AS transaction_id,
    SAFE_CAST(ecommerce.purchase_revenue_in_usd AS NUMERIC) AS amount_usd,
    SAFE_CAST(ecommerce.purchase_revenue AS NUMERIC) AS local_amount,
    items,
    (SELECT AS STRUCT
      COUNTIF(key = 'ga_session_id') AS sid_keys,
      COUNT(DISTINCT IF(key = 'ga_session_id', value.int_value, NULL)) AS sid_values,
      MAX(IF(key = 'ga_session_id', value.int_value, NULL)) AS sid,
      IF(COUNT(DISTINCT IF(key = 'currency', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'currency', observed(value.string_value), NULL)), NULL) AS currency,
      IF(COUNT(DISTINCT IF(key = 'source', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'source', observed(value.string_value), NULL)), NULL) AS session_source,
      IF(COUNT(DISTINCT IF(key = 'medium', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'medium', observed(value.string_value), NULL)), NULL) AS session_medium,
      IF(COUNT(DISTINCT IF(key = 'campaign', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'campaign', observed(value.string_value), NULL)), NULL) AS session_campaign
      FROM UNNEST(event_params)) AS params
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
),
events AS (
  SELECT
    suffix, day, ts, name, bundle, uid, login_id, device, country, raw.source AS source, medium, campaign,
    transaction_id, amount_usd, local_amount, items,
    IF(params.sid_values = 1 AND params.sid > 0, params.sid, NULL) AS sid,
    params.sid_keys, params.sid_values, params.currency,
    params.session_source, params.session_medium, params.session_campaign
  FROM source AS raw
),
facts AS (
  SELECT
    day, ts, name, uid, sid, device, country, source, medium, campaign,
    transaction_id, amount_usd, items, session_source, session_medium, session_campaign
  FROM events
  WHERE day BETWEEN DATE '2020-11-01' AND DATE '2021-01-31'
)


, active AS (
  SELECT DISTINCT uid, day FROM facts WHERE uid IS NOT NULL
),
users AS (
  SELECT uid, MIN(day) AS first_day FROM active GROUP BY uid
),
cohorts AS (
  SELECT grain, cohort, horizon, COUNT(*) AS cohort_users, COUNTIF(a.uid IS NOT NULL) AS returned,
    CASE grain WHEN 'day' THEN cohort ELSE DATE_ADD(cohort, INTERVAL 6 DAY) END AS enrollment_end
  FROM users u
  CROSS JOIN UNNEST([STRUCT('day' AS grain, first_day AS cohort),
    ('week', DATE_TRUNC(first_day, WEEK(MONDAY)))])
  CROSS JOIN UNNEST([1, 7, 14, 30]) AS horizon
  LEFT JOIN active a ON a.uid = u.uid AND a.day = DATE_ADD(u.first_day, INTERVAL horizon DAY)
  GROUP BY grain, cohort, horizon
)
SELECT grain, cohort, horizon, cohort_users,
  cohort < DATE '2020-11-01' OR enrollment_end > DATE '2021-01-31' AS partial_enrollment,
  DATE_ADD(enrollment_end, INTERVAL horizon DAY) <= DATE '2021-01-31' AS mature,
  IF(DATE_ADD(enrollment_end, INTERVAL horizon DAY) <= DATE '2021-01-31', returned, NULL) AS retained,
  IF(DATE_ADD(enrollment_end, INTERVAL horizon DAY) <= DATE '2021-01-31',
     SAFE_DIVIDE(returned, cohort_users), NULL) AS retention
FROM cohorts
ORDER BY grain, cohort, horizon;
```

## 7. Покупки и наблюдаемая выручка

Сводит дедуплицированные заказы по дням и по полному периоду. Денежные метрики используют доступные значения USD. Строка `grain = window` содержит итоги и повторных покупателей.

- **CSV** — `revenue.csv`.
- **Путь от корня проекта** — `cases/ga4_ecommerce/exports/2026-12-04/revenue.csv`.
- **Столбцы в порядке выдачи** — `grain`, `day`, `users`, `orders`, `buyers`, `priced_orders`, `revenue_usd`, `aov_usd`, `revenue_per_user_usd`, `revenue_per_buyer_usd`, `purchase_conversion`, `complete_usd_buyers`, `repeat_buyers`, `repeat_buyer_rate`.

```sql
CREATE TEMP FUNCTION observed(value STRING) AS (
  IF(LOWER(TRIM(value)) IN ('', '<other>', '(not set)', 'null'), NULL, TRIM(value))
);

WITH source AS (
  SELECT
    _TABLE_SUFFIX AS suffix, SAFE.PARSE_DATE('%Y%m%d', event_date) AS day,
    event_timestamp AS ts, event_name AS name, event_bundle_sequence_id AS bundle,
    observed(user_pseudo_id) AS uid, observed(user_id) AS login_id,
    observed(device.category) AS device, observed(geo.country) AS country,
    observed(traffic_source.source) AS source, observed(traffic_source.medium) AS medium,
    observed(traffic_source.name) AS campaign,
    observed(ecommerce.transaction_id) AS transaction_id,
    SAFE_CAST(ecommerce.purchase_revenue_in_usd AS NUMERIC) AS amount_usd,
    SAFE_CAST(ecommerce.purchase_revenue AS NUMERIC) AS local_amount,
    items,
    (SELECT AS STRUCT
      COUNTIF(key = 'ga_session_id') AS sid_keys,
      COUNT(DISTINCT IF(key = 'ga_session_id', value.int_value, NULL)) AS sid_values,
      MAX(IF(key = 'ga_session_id', value.int_value, NULL)) AS sid,
      IF(COUNT(DISTINCT IF(key = 'currency', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'currency', observed(value.string_value), NULL)), NULL) AS currency,
      IF(COUNT(DISTINCT IF(key = 'source', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'source', observed(value.string_value), NULL)), NULL) AS session_source,
      IF(COUNT(DISTINCT IF(key = 'medium', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'medium', observed(value.string_value), NULL)), NULL) AS session_medium,
      IF(COUNT(DISTINCT IF(key = 'campaign', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'campaign', observed(value.string_value), NULL)), NULL) AS session_campaign
      FROM UNNEST(event_params)) AS params
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
),
events AS (
  SELECT
    suffix, day, ts, name, bundle, uid, login_id, device, country, raw.source AS source, medium, campaign,
    transaction_id, amount_usd, local_amount, items,
    IF(params.sid_values = 1 AND params.sid > 0, params.sid, NULL) AS sid,
    params.sid_keys, params.sid_values, params.currency,
    params.session_source, params.session_medium, params.session_campaign
  FROM source AS raw
),
facts AS (
  SELECT
    day, ts, name, uid, sid, device, country, source, medium, campaign,
    transaction_id, amount_usd, items, session_source, session_medium, session_campaign
  FROM events
  WHERE day BETWEEN DATE '2020-11-01' AND DATE '2021-01-31'
)

, purchases AS (
  SELECT transaction_id, uid, sid, ts, day, amount_usd, items,
    COUNT(DISTINCT uid) OVER (PARTITION BY transaction_id) AS owners,
    COUNT(DISTINCT amount_usd) OVER (PARTITION BY transaction_id) AS amounts,
    MAX(amount_usd) OVER (PARTITION BY transaction_id) AS known_amount,
    COUNTIF(amount_usd < 0) OVER (PARTITION BY transaction_id) AS negatives
  FROM facts
  WHERE name = 'purchase' AND transaction_id IS NOT NULL
),
orders AS (
  SELECT transaction_id, uid, sid, day,
    IF(amounts = 1 AND negatives = 0, known_amount, NULL) AS amount_usd, items
  FROM purchases
  WHERE owners = 1 AND uid IS NOT NULL
  QUALIFY ROW_NUMBER() OVER (
    PARTITION BY transaction_id
    ORDER BY ts IS NULL, ts, amount_usd IS NULL, day, sid IS NULL, sid, TO_JSON_STRING(items)
  ) = 1
)

, buyers AS (
  SELECT uid, COUNT(*) AS order_count, COUNT(amount_usd) AS priced_order_count FROM orders GROUP BY uid
),
periods AS (
  SELECT day, 'day' AS grain FROM UNNEST(GENERATE_DATE_ARRAY(DATE '2020-11-01', DATE '2021-01-31')) AS day
  UNION ALL SELECT NULL, 'window'
),
audience AS (
  SELECT day, IF(GROUPING(day) = 1, 'window', 'day') AS grain, COUNT(DISTINCT uid) AS users
  FROM facts
  GROUP BY GROUPING SETS ((day), ())
),
totals AS (
  SELECT day, IF(GROUPING(day) = 1, 'window', 'day') AS grain,
    COUNT(*) AS orders, COUNT(DISTINCT uid) AS buyers,
    COUNT(amount_usd) AS priced_orders, SUM(amount_usd) AS revenue_usd
  FROM orders
  GROUP BY GROUPING SETS ((day), ())
)
SELECT p.grain, p.day, COALESCE(a.users, 0) AS users, COALESCE(t.orders, 0) AS orders,
  COALESCE(t.buyers, 0) AS buyers, COALESCE(t.priced_orders, 0) AS priced_orders,
  IF(COALESCE(t.orders, 0) = 0, 0, t.revenue_usd) AS revenue_usd,
  SAFE_DIVIDE(t.revenue_usd, t.priced_orders) AS aov_usd,
  SAFE_DIVIDE(IF(COALESCE(t.orders, 0) = 0, 0, t.revenue_usd), a.users) AS revenue_per_user_usd,
  SAFE_DIVIDE(t.revenue_usd, t.buyers) AS revenue_per_buyer_usd,
  SAFE_DIVIDE(COALESCE(t.buyers, 0), a.users) AS purchase_conversion,
  IF(p.grain = 'window', (SELECT COUNTIF(order_count = priced_order_count) FROM buyers), NULL)
    AS complete_usd_buyers,
  IF(p.grain = 'window', (SELECT COUNTIF(order_count >= 2) FROM buyers), NULL) AS repeat_buyers,
  IF(p.grain = 'window',
     SAFE_DIVIDE((SELECT COUNTIF(order_count >= 2) FROM buyers), t.buyers), NULL) AS repeat_buyer_rate
FROM periods p
LEFT JOIN audience a ON p.grain = a.grain AND p.day IS NOT DISTINCT FROM a.day
LEFT JOIN totals t ON p.grain = t.grain AND p.day IS NOT DISTINCT FROM t.day
ORDER BY p.grain, p.day;
```

## 8. Товары и категории

Разворачивает позиции внутри заказов и показывает объём, количество заказов и наблюдаемую выручку позиций в USD на уровне товара и категории. Два уровня агрегации рассматриваются отдельно.

- **CSV** — `products.csv`.
- **Путь от корня проекта** — `cases/ga4_ecommerce/exports/2026-12-04/products.csv`.
- **Столбцы в порядке выдачи** — `grain`, `category`, `item_id`, `item_name`, `orders`, `item_rows`, `quantity`, `priced_item_rows`, `item_revenue_usd`.

```sql
CREATE TEMP FUNCTION observed(value STRING) AS (
  IF(LOWER(TRIM(value)) IN ('', '<other>', '(not set)', 'null'), NULL, TRIM(value))
);

WITH source AS (
  SELECT
    _TABLE_SUFFIX AS suffix, SAFE.PARSE_DATE('%Y%m%d', event_date) AS day,
    event_timestamp AS ts, event_name AS name, event_bundle_sequence_id AS bundle,
    observed(user_pseudo_id) AS uid, observed(user_id) AS login_id,
    observed(device.category) AS device, observed(geo.country) AS country,
    observed(traffic_source.source) AS source, observed(traffic_source.medium) AS medium,
    observed(traffic_source.name) AS campaign,
    observed(ecommerce.transaction_id) AS transaction_id,
    SAFE_CAST(ecommerce.purchase_revenue_in_usd AS NUMERIC) AS amount_usd,
    SAFE_CAST(ecommerce.purchase_revenue AS NUMERIC) AS local_amount,
    items,
    (SELECT AS STRUCT
      COUNTIF(key = 'ga_session_id') AS sid_keys,
      COUNT(DISTINCT IF(key = 'ga_session_id', value.int_value, NULL)) AS sid_values,
      MAX(IF(key = 'ga_session_id', value.int_value, NULL)) AS sid,
      IF(COUNT(DISTINCT IF(key = 'currency', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'currency', observed(value.string_value), NULL)), NULL) AS currency,
      IF(COUNT(DISTINCT IF(key = 'source', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'source', observed(value.string_value), NULL)), NULL) AS session_source,
      IF(COUNT(DISTINCT IF(key = 'medium', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'medium', observed(value.string_value), NULL)), NULL) AS session_medium,
      IF(COUNT(DISTINCT IF(key = 'campaign', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'campaign', observed(value.string_value), NULL)), NULL) AS session_campaign
      FROM UNNEST(event_params)) AS params
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
),
events AS (
  SELECT
    suffix, day, ts, name, bundle, uid, login_id, device, country, raw.source AS source, medium, campaign,
    transaction_id, amount_usd, local_amount, items,
    IF(params.sid_values = 1 AND params.sid > 0, params.sid, NULL) AS sid,
    params.sid_keys, params.sid_values, params.currency,
    params.session_source, params.session_medium, params.session_campaign
  FROM source AS raw
),
facts AS (
  SELECT
    day, ts, name, uid, sid, device, country, source, medium, campaign,
    transaction_id, amount_usd, items, session_source, session_medium, session_campaign
  FROM events
  WHERE day BETWEEN DATE '2020-11-01' AND DATE '2021-01-31'
)

, purchases AS (
  SELECT transaction_id, uid, sid, ts, day, amount_usd, items,
    COUNT(DISTINCT uid) OVER (PARTITION BY transaction_id) AS owners,
    COUNT(DISTINCT amount_usd) OVER (PARTITION BY transaction_id) AS amounts,
    MAX(amount_usd) OVER (PARTITION BY transaction_id) AS known_amount,
    COUNTIF(amount_usd < 0) OVER (PARTITION BY transaction_id) AS negatives
  FROM facts
  WHERE name = 'purchase' AND transaction_id IS NOT NULL
),
orders AS (
  SELECT transaction_id, uid, sid, day,
    IF(amounts = 1 AND negatives = 0, known_amount, NULL) AS amount_usd, items
  FROM purchases
  WHERE owners = 1 AND uid IS NOT NULL
  QUALIFY ROW_NUMBER() OVER (
    PARTITION BY transaction_id
    ORDER BY ts IS NULL, ts, amount_usd IS NULL, day, sid IS NULL, sid, TO_JSON_STRING(items)
  ) = 1
)

, lines AS (
  SELECT transaction_id, observed(item.item_id) AS item_id, observed(item.item_name) AS item_name,
    observed(item.item_category) AS category, item.quantity,
    SAFE_CAST(item.item_revenue_in_usd AS NUMERIC) AS amount
  FROM orders
  CROSS JOIN UNNEST(items) AS item
)
SELECT IF(GROUPING(item_id) = 1, 'category', 'item') AS grain,
  category, item_id, item_name, COUNT(DISTINCT transaction_id) AS orders,
  COUNT(*) AS item_rows, SUM(quantity) AS quantity,
  COUNTIF(amount >= 0) AS priced_item_rows, SUM(IF(amount >= 0, amount, NULL)) AS item_revenue_usd
FROM lines
GROUP BY GROUPING SETS ((category, item_id, item_name), (category))
ORDER BY grain, item_revenue_usd DESC, category, item_id, item_name;
```

## 9. Пользовательские сегменты

Сравнивает каналы и кампании первого привлечения, устройства, страны, активность и покупательское поведение. Показывает конверсию, покрытую выручку и D7 среди пользователей со зрелым окном.

- **CSV** — `segments.csv`.
- **Путь от корня проекта** — `cases/ga4_ecommerce/exports/2026-12-04/segments.csv`.
- **Столбцы в порядке выдачи** — `dimension`, `label`, `users`, `sessions`, `buyers`, `orders`, `priced_orders`, `revenue_usd`, `aov_usd`, `purchase_conversion`, `mature_d7_users`, `retained_d7_users`, `retention_d7`.

```sql
CREATE TEMP FUNCTION observed(value STRING) AS (
  IF(LOWER(TRIM(value)) IN ('', '<other>', '(not set)', 'null'), NULL, TRIM(value))
);

WITH source AS (
  SELECT
    _TABLE_SUFFIX AS suffix, SAFE.PARSE_DATE('%Y%m%d', event_date) AS day,
    event_timestamp AS ts, event_name AS name, event_bundle_sequence_id AS bundle,
    observed(user_pseudo_id) AS uid, observed(user_id) AS login_id,
    observed(device.category) AS device, observed(geo.country) AS country,
    observed(traffic_source.source) AS source, observed(traffic_source.medium) AS medium,
    observed(traffic_source.name) AS campaign,
    observed(ecommerce.transaction_id) AS transaction_id,
    SAFE_CAST(ecommerce.purchase_revenue_in_usd AS NUMERIC) AS amount_usd,
    SAFE_CAST(ecommerce.purchase_revenue AS NUMERIC) AS local_amount,
    items,
    (SELECT AS STRUCT
      COUNTIF(key = 'ga_session_id') AS sid_keys,
      COUNT(DISTINCT IF(key = 'ga_session_id', value.int_value, NULL)) AS sid_values,
      MAX(IF(key = 'ga_session_id', value.int_value, NULL)) AS sid,
      IF(COUNT(DISTINCT IF(key = 'currency', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'currency', observed(value.string_value), NULL)), NULL) AS currency,
      IF(COUNT(DISTINCT IF(key = 'source', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'source', observed(value.string_value), NULL)), NULL) AS session_source,
      IF(COUNT(DISTINCT IF(key = 'medium', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'medium', observed(value.string_value), NULL)), NULL) AS session_medium,
      IF(COUNT(DISTINCT IF(key = 'campaign', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'campaign', observed(value.string_value), NULL)), NULL) AS session_campaign
      FROM UNNEST(event_params)) AS params
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
),
events AS (
  SELECT
    suffix, day, ts, name, bundle, uid, login_id, device, country, raw.source AS source, medium, campaign,
    transaction_id, amount_usd, local_amount, items,
    IF(params.sid_values = 1 AND params.sid > 0, params.sid, NULL) AS sid,
    params.sid_keys, params.sid_values, params.currency,
    params.session_source, params.session_medium, params.session_campaign
  FROM source AS raw
),
facts AS (
  SELECT
    day, ts, name, uid, sid, device, country, source, medium, campaign,
    transaction_id, amount_usd, items, session_source, session_medium, session_campaign
  FROM events
  WHERE day BETWEEN DATE '2020-11-01' AND DATE '2021-01-31'
)

, purchases AS (
  SELECT transaction_id, uid, sid, ts, day, amount_usd, items,
    COUNT(DISTINCT uid) OVER (PARTITION BY transaction_id) AS owners,
    COUNT(DISTINCT amount_usd) OVER (PARTITION BY transaction_id) AS amounts,
    MAX(amount_usd) OVER (PARTITION BY transaction_id) AS known_amount,
    COUNTIF(amount_usd < 0) OVER (PARTITION BY transaction_id) AS negatives
  FROM facts
  WHERE name = 'purchase' AND transaction_id IS NOT NULL
),
orders AS (
  SELECT transaction_id, uid, sid, day,
    IF(amounts = 1 AND negatives = 0, known_amount, NULL) AS amount_usd, items
  FROM purchases
  WHERE owners = 1 AND uid IS NOT NULL
  QUALIFY ROW_NUMBER() OVER (
    PARTITION BY transaction_id
    ORDER BY ts IS NULL, ts, amount_usd IS NULL, day, sid IS NULL, sid, TO_JSON_STRING(items)
  ) = 1
)

, firsts AS (
  SELECT uid, day AS first_day, device, country, source, medium, campaign
  FROM facts WHERE uid IS NOT NULL
  QUALIFY ROW_NUMBER() OVER (PARTITION BY uid ORDER BY day, ts IS NULL, ts,
    device IS NULL, device, country IS NULL, country, source IS NULL, source,
    medium IS NULL, medium, campaign IS NULL, campaign) = 1
),
engagement AS (
  SELECT f.uid, COUNT(DISTINCT f.day) AS active_days,
    COUNT(DISTINCT f.sid) AS sessions,
    LOGICAL_OR(f.day = DATE_ADD(u.first_day, INTERVAL 7 DAY)) AS returned_d7
  FROM facts f JOIN firsts u USING (uid)
  GROUP BY f.uid
),
commerce AS (
  SELECT uid, COUNT(*) AS orders, COUNT(amount_usd) AS priced_orders, SUM(amount_usd) AS revenue_usd
  FROM orders GROUP BY uid
)
SELECT d.dimension, d.label, COUNT(*) AS users, SUM(e.sessions) AS sessions,
  COUNTIF(c.orders > 0) AS buyers, SUM(COALESCE(c.orders, 0)) AS orders,
  SUM(COALESCE(c.priced_orders, 0)) AS priced_orders,
  IF(COUNTIF(c.orders > 0) = 0, 0, SUM(c.revenue_usd)) AS revenue_usd,
  SAFE_DIVIDE(SUM(c.revenue_usd), SUM(c.priced_orders)) AS aov_usd,
  SAFE_DIVIDE(COUNTIF(c.orders > 0), COUNT(*)) AS purchase_conversion,
  COUNTIF(u.first_day <= DATE '2021-01-24') AS mature_d7_users,
  COUNTIF(u.first_day <= DATE '2021-01-24' AND e.returned_d7) AS retained_d7_users,
  SAFE_DIVIDE(COUNTIF(u.first_day <= DATE '2021-01-24' AND e.returned_d7),
    COUNTIF(u.first_day <= DATE '2021-01-24')) AS retention_d7
FROM firsts u JOIN engagement e USING (uid) LEFT JOIN commerce c USING (uid)
CROSS JOIN UNNEST(ARRAY<STRUCT<dimension STRING, label STRING>>[
  ('first_user_channel', TO_JSON_STRING(STRUCT(u.source, u.medium))),
  ('first_user_campaign', u.campaign), ('first_device', u.device), ('first_country', u.country),
  ('active_days', CASE WHEN e.active_days = 1 THEN '1' WHEN e.active_days <= 4 THEN '2–4' ELSE '5+' END),
  ('purchases', CASE COALESCE(c.orders, 0) WHEN 0 THEN 'None' WHEN 1 THEN 'One' ELSE 'Repeat' END)
]) AS d
GROUP BY d.dimension, d.label
ORDER BY dimension, users DESC, label;
```

## 10. Атрибуция сессий

Группирует сессии по доступным параметрам источника, канала и кампании, связывает с заказами и рассчитывает сессионную конверсию. Пустые атрибуты сохраняются.

- **CSV** — `session_channels.csv`.
- **Путь от корня проекта** — `cases/ga4_ecommerce/exports/2026-12-04/session_channels.csv`.
- **Столбцы в порядке выдачи** — `session_source`, `session_medium`, `session_campaign`, `users`, `sessions`, `buying_sessions`, `orders`, `priced_orders`, `revenue_usd`, `aov_usd`, `session_conversion`.

```sql
CREATE TEMP FUNCTION observed(value STRING) AS (
  IF(LOWER(TRIM(value)) IN ('', '<other>', '(not set)', 'null'), NULL, TRIM(value))
);

WITH source AS (
  SELECT
    _TABLE_SUFFIX AS suffix, SAFE.PARSE_DATE('%Y%m%d', event_date) AS day,
    event_timestamp AS ts, event_name AS name, event_bundle_sequence_id AS bundle,
    observed(user_pseudo_id) AS uid, observed(user_id) AS login_id,
    observed(device.category) AS device, observed(geo.country) AS country,
    observed(traffic_source.source) AS source, observed(traffic_source.medium) AS medium,
    observed(traffic_source.name) AS campaign,
    observed(ecommerce.transaction_id) AS transaction_id,
    SAFE_CAST(ecommerce.purchase_revenue_in_usd AS NUMERIC) AS amount_usd,
    SAFE_CAST(ecommerce.purchase_revenue AS NUMERIC) AS local_amount,
    items,
    (SELECT AS STRUCT
      COUNTIF(key = 'ga_session_id') AS sid_keys,
      COUNT(DISTINCT IF(key = 'ga_session_id', value.int_value, NULL)) AS sid_values,
      MAX(IF(key = 'ga_session_id', value.int_value, NULL)) AS sid,
      IF(COUNT(DISTINCT IF(key = 'currency', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'currency', observed(value.string_value), NULL)), NULL) AS currency,
      IF(COUNT(DISTINCT IF(key = 'source', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'source', observed(value.string_value), NULL)), NULL) AS session_source,
      IF(COUNT(DISTINCT IF(key = 'medium', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'medium', observed(value.string_value), NULL)), NULL) AS session_medium,
      IF(COUNT(DISTINCT IF(key = 'campaign', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'campaign', observed(value.string_value), NULL)), NULL) AS session_campaign
      FROM UNNEST(event_params)) AS params
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
),
events AS (
  SELECT
    suffix, day, ts, name, bundle, uid, login_id, device, country, raw.source AS source, medium, campaign,
    transaction_id, amount_usd, local_amount, items,
    IF(params.sid_values = 1 AND params.sid > 0, params.sid, NULL) AS sid,
    params.sid_keys, params.sid_values, params.currency,
    params.session_source, params.session_medium, params.session_campaign
  FROM source AS raw
),
facts AS (
  SELECT
    day, ts, name, uid, sid, device, country, source, medium, campaign,
    transaction_id, amount_usd, items, session_source, session_medium, session_campaign
  FROM events
  WHERE day BETWEEN DATE '2020-11-01' AND DATE '2021-01-31'
)

, purchases AS (
  SELECT transaction_id, uid, sid, ts, day, amount_usd, items,
    COUNT(DISTINCT uid) OVER (PARTITION BY transaction_id) AS owners,
    COUNT(DISTINCT amount_usd) OVER (PARTITION BY transaction_id) AS amounts,
    MAX(amount_usd) OVER (PARTITION BY transaction_id) AS known_amount,
    COUNTIF(amount_usd < 0) OVER (PARTITION BY transaction_id) AS negatives
  FROM facts
  WHERE name = 'purchase' AND transaction_id IS NOT NULL
),
orders AS (
  SELECT transaction_id, uid, sid, day,
    IF(amounts = 1 AND negatives = 0, known_amount, NULL) AS amount_usd, items
  FROM purchases
  WHERE owners = 1 AND uid IS NOT NULL
  QUALIFY ROW_NUMBER() OVER (
    PARTITION BY transaction_id
    ORDER BY ts IS NULL, ts, amount_usd IS NULL, day, sid IS NULL, sid, TO_JSON_STRING(items)
  ) = 1
)

, sessions AS (
  SELECT uid, sid, session_source, session_medium, session_campaign
  FROM facts
  WHERE uid IS NOT NULL AND sid IS NOT NULL
  QUALIFY ROW_NUMBER() OVER (PARTITION BY uid, sid ORDER BY
    (session_source IS NULL AND session_medium IS NULL AND session_campaign IS NULL),
    ts IS NULL, ts, session_source, session_medium, session_campaign) = 1
),
session_orders AS (
  SELECT uid, sid, COUNT(*) AS orders, COUNT(amount_usd) AS priced_orders,
    SUM(amount_usd) AS revenue_usd
  FROM orders
  WHERE sid IS NOT NULL
  GROUP BY uid, sid
)
SELECT session_source, session_medium, session_campaign,
  COUNT(DISTINCT uid) AS users, COUNT(*) AS sessions, COUNTIF(orders > 0) AS buying_sessions,
  SUM(COALESCE(orders, 0)) AS orders, SUM(COALESCE(priced_orders, 0)) AS priced_orders,
  IF(COUNTIF(orders > 0) = 0, 0, SUM(revenue_usd)) AS revenue_usd,
  SAFE_DIVIDE(SUM(revenue_usd), SUM(priced_orders)) AS aov_usd,
  SAFE_DIVIDE(COUNTIF(orders > 0), COUNT(*)) AS session_conversion
FROM sessions LEFT JOIN session_orders USING (uid, sid)
GROUP BY session_source, session_medium, session_campaign
ORDER BY sessions DESC, session_source, session_medium, session_campaign;
```

## 11. RFM-сегменты покупателей

Распределяет покупателей по давности, частоте и наблюдаемой сумме заказов. Результат может содержать ноль строк, если не выполнены пороги достаточности и покрытия полными суммами USD.

- **CSV** — `buyer_segments.csv`.
- **Путь от корня проекта** — `cases/ga4_ecommerce/exports/2026-12-04/buyer_segments.csv`.
- **Столбцы в порядке выдачи** — `r`, `f`, `m`, `buyers`, `mean_recency_days`, `mean_orders`, `revenue_usd`.

```sql
CREATE TEMP FUNCTION observed(value STRING) AS (
  IF(LOWER(TRIM(value)) IN ('', '<other>', '(not set)', 'null'), NULL, TRIM(value))
);

WITH source AS (
  SELECT
    _TABLE_SUFFIX AS suffix, SAFE.PARSE_DATE('%Y%m%d', event_date) AS day,
    event_timestamp AS ts, event_name AS name, event_bundle_sequence_id AS bundle,
    observed(user_pseudo_id) AS uid, observed(user_id) AS login_id,
    observed(device.category) AS device, observed(geo.country) AS country,
    observed(traffic_source.source) AS source, observed(traffic_source.medium) AS medium,
    observed(traffic_source.name) AS campaign,
    observed(ecommerce.transaction_id) AS transaction_id,
    SAFE_CAST(ecommerce.purchase_revenue_in_usd AS NUMERIC) AS amount_usd,
    SAFE_CAST(ecommerce.purchase_revenue AS NUMERIC) AS local_amount,
    items,
    (SELECT AS STRUCT
      COUNTIF(key = 'ga_session_id') AS sid_keys,
      COUNT(DISTINCT IF(key = 'ga_session_id', value.int_value, NULL)) AS sid_values,
      MAX(IF(key = 'ga_session_id', value.int_value, NULL)) AS sid,
      IF(COUNT(DISTINCT IF(key = 'currency', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'currency', observed(value.string_value), NULL)), NULL) AS currency,
      IF(COUNT(DISTINCT IF(key = 'source', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'source', observed(value.string_value), NULL)), NULL) AS session_source,
      IF(COUNT(DISTINCT IF(key = 'medium', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'medium', observed(value.string_value), NULL)), NULL) AS session_medium,
      IF(COUNT(DISTINCT IF(key = 'campaign', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'campaign', observed(value.string_value), NULL)), NULL) AS session_campaign
      FROM UNNEST(event_params)) AS params
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
),
events AS (
  SELECT
    suffix, day, ts, name, bundle, uid, login_id, device, country, raw.source AS source, medium, campaign,
    transaction_id, amount_usd, local_amount, items,
    IF(params.sid_values = 1 AND params.sid > 0, params.sid, NULL) AS sid,
    params.sid_keys, params.sid_values, params.currency,
    params.session_source, params.session_medium, params.session_campaign
  FROM source AS raw
),
facts AS (
  SELECT
    day, ts, name, uid, sid, device, country, source, medium, campaign,
    transaction_id, amount_usd, items, session_source, session_medium, session_campaign
  FROM events
  WHERE day BETWEEN DATE '2020-11-01' AND DATE '2021-01-31'
)

, purchases AS (
  SELECT transaction_id, uid, sid, ts, day, amount_usd, items,
    COUNT(DISTINCT uid) OVER (PARTITION BY transaction_id) AS owners,
    COUNT(DISTINCT amount_usd) OVER (PARTITION BY transaction_id) AS amounts,
    MAX(amount_usd) OVER (PARTITION BY transaction_id) AS known_amount,
    COUNTIF(amount_usd < 0) OVER (PARTITION BY transaction_id) AS negatives
  FROM facts
  WHERE name = 'purchase' AND transaction_id IS NOT NULL
),
orders AS (
  SELECT transaction_id, uid, sid, day,
    IF(amounts = 1 AND negatives = 0, known_amount, NULL) AS amount_usd, items
  FROM purchases
  WHERE owners = 1 AND uid IS NOT NULL
  QUALIFY ROW_NUMBER() OVER (
    PARTITION BY transaction_id
    ORDER BY ts IS NULL, ts, amount_usd IS NULL, day, sid IS NULL, sid, TO_JSON_STRING(items)
  ) = 1
)

, customers AS (
  SELECT uid, DATE_DIFF(DATE '2021-01-31', MAX(day), DAY) AS recency_days,
    COUNT(*) AS frequency, SUM(amount_usd) AS monetary_usd
  FROM orders GROUP BY uid
  HAVING COUNT(*) = COUNT(amount_usd)
),
eligible AS (
  SELECT COUNT(*) AS covered_buyers
  FROM customers
  HAVING COUNT(*) >= 30 AND SAFE_DIVIDE(COUNT(*), (SELECT COUNT(DISTINCT uid) FROM orders)) >= 0.8
),
ranked AS (
  SELECT recency_days, frequency, monetary_usd,
    CAST(CEIL(3 * CUME_DIST() OVER (ORDER BY recency_days DESC)) AS INT64) AS r,
    CAST(CEIL(3 * CUME_DIST() OVER (ORDER BY frequency)) AS INT64) AS f,
    CAST(CEIL(3 * CUME_DIST() OVER (ORDER BY monetary_usd)) AS INT64) AS m
  FROM customers CROSS JOIN eligible
)
SELECT r, f, m, COUNT(*) AS buyers, AVG(recency_days) AS mean_recency_days,
  AVG(frequency) AS mean_orders, SUM(monetary_usd) AS revenue_usd
FROM ranked
GROUP BY r, f, m
ORDER BY buyers DESC, r, f, m;
```

## 12. Распределение сумм заказов

Считает число дедуплицированных заказов по каждой доступной сумме в USD для графика распределения и сверки выручки и среднего чека.

- **CSV** — `order_values.csv`.
- **Путь от корня проекта** — `cases/ga4_ecommerce/exports/2026-12-04/order_values.csv`.
- **Столбцы в порядке выдачи** — `amount_usd`, `orders`.

```sql
CREATE TEMP FUNCTION observed(value STRING) AS (
  IF(LOWER(TRIM(value)) IN ('', '<other>', '(not set)', 'null'), NULL, TRIM(value))
);

WITH source AS (
  SELECT
    _TABLE_SUFFIX AS suffix, SAFE.PARSE_DATE('%Y%m%d', event_date) AS day,
    event_timestamp AS ts, event_name AS name, event_bundle_sequence_id AS bundle,
    observed(user_pseudo_id) AS uid, observed(user_id) AS login_id,
    observed(device.category) AS device, observed(geo.country) AS country,
    observed(traffic_source.source) AS source, observed(traffic_source.medium) AS medium,
    observed(traffic_source.name) AS campaign,
    observed(ecommerce.transaction_id) AS transaction_id,
    SAFE_CAST(ecommerce.purchase_revenue_in_usd AS NUMERIC) AS amount_usd,
    SAFE_CAST(ecommerce.purchase_revenue AS NUMERIC) AS local_amount,
    items,
    (SELECT AS STRUCT
      COUNTIF(key = 'ga_session_id') AS sid_keys,
      COUNT(DISTINCT IF(key = 'ga_session_id', value.int_value, NULL)) AS sid_values,
      MAX(IF(key = 'ga_session_id', value.int_value, NULL)) AS sid,
      IF(COUNT(DISTINCT IF(key = 'currency', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'currency', observed(value.string_value), NULL)), NULL) AS currency,
      IF(COUNT(DISTINCT IF(key = 'source', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'source', observed(value.string_value), NULL)), NULL) AS session_source,
      IF(COUNT(DISTINCT IF(key = 'medium', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'medium', observed(value.string_value), NULL)), NULL) AS session_medium,
      IF(COUNT(DISTINCT IF(key = 'campaign', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'campaign', observed(value.string_value), NULL)), NULL) AS session_campaign
      FROM UNNEST(event_params)) AS params
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
),
events AS (
  SELECT
    suffix, day, ts, name, bundle, uid, login_id, device, country, raw.source AS source, medium, campaign,
    transaction_id, amount_usd, local_amount, items,
    IF(params.sid_values = 1 AND params.sid > 0, params.sid, NULL) AS sid,
    params.sid_keys, params.sid_values, params.currency,
    params.session_source, params.session_medium, params.session_campaign
  FROM source AS raw
),
facts AS (
  SELECT
    day, ts, name, uid, sid, device, country, source, medium, campaign,
    transaction_id, amount_usd, items, session_source, session_medium, session_campaign
  FROM events
  WHERE day BETWEEN DATE '2020-11-01' AND DATE '2021-01-31'
)

, purchases AS (
  SELECT transaction_id, uid, sid, ts, day, amount_usd, items,
    COUNT(DISTINCT uid) OVER (PARTITION BY transaction_id) AS owners,
    COUNT(DISTINCT amount_usd) OVER (PARTITION BY transaction_id) AS amounts,
    MAX(amount_usd) OVER (PARTITION BY transaction_id) AS known_amount,
    COUNTIF(amount_usd < 0) OVER (PARTITION BY transaction_id) AS negatives
  FROM facts
  WHERE name = 'purchase' AND transaction_id IS NOT NULL
),
orders AS (
  SELECT transaction_id, uid, sid, day,
    IF(amounts = 1 AND negatives = 0, known_amount, NULL) AS amount_usd, items
  FROM purchases
  WHERE owners = 1 AND uid IS NOT NULL
  QUALIFY ROW_NUMBER() OVER (
    PARTITION BY transaction_id
    ORDER BY ts IS NULL, ts, amount_usd IS NULL, day, sid IS NULL, sid, TO_JSON_STRING(items)
  ) = 1
)

SELECT amount_usd, COUNT(*) AS orders
FROM orders
WHERE amount_usd IS NOT NULL
GROUP BY amount_usd
ORDER BY amount_usd;
```

## Проверка после выгрузки

Из корня ProductPulse выполните:

```powershell
python -m cases.ga4_ecommerce.analysis verify cases/ga4_ecommerce/exports/2026-12-04
```

Скрипт проверяет наличие всех 12 CSV, согласованность периода и объёмов, последовательность воронки, удержание и денежные итоги. Ноутбук по умолчанию читает тот же каталог через `load_run`. Если CSV сохранены в другом каталоге, перед запуском ядра задайте абсолютный путь в `GA4_EXPORT_DIR`. [Ноутбук](ga4_ecommerce.ipynb) · [Запуск и визуализация](README.md#verify-and-chart)
