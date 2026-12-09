# Source and data dictionary

Google publishes an obfuscated sample of Google Merchandise Store ecommerce events under the BigQuery Public Dataset Program. The documented dates are 2020-11-01 through 2021-01-31, inclusive. Use the US location and `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`. Table inventory and source quality queries independently test the documented period. [Dataset documentation](https://developers.google.com/analytics/bigquery/web-ecommerce-demo-dataset) · [Public datasets](https://cloud.google.com/bigquery/public-data)

One row represents an exported event. Repeated records carry event parameters and item lines. The dictionary below describes the documented export schema used by the queries. The sample's physical schema needs confirmation in the authorized job. [GA4 export schema](https://support.google.com/analytics/answer/7029846)

| Source field | Type | Use |
| --- | --- | --- |
| `_TABLE_SUFFIX`, `event_date` | STRING | Physical daily-table suffix and property-local event date, both YYYYMMDD. The time zone name is not assumed. |
| `event_timestamp`, `event_bundle_sequence_id` | INTEGER | UTC microseconds and bundle sequence. Timestamp ties are possible and the bundle field is used only in signature diagnostics. |
| `event_name` | STRING | Funnel events and event-type distributions. |
| `user_pseudo_id`, `user_id` | STRING | Pseudonymous analytics identity and optional login ID. Login IDs are counted for coverage only. No cross-device merging. |
| `event_params[].key`, `value.int_value`, `value.string_value` | REPEATED RECORD | Session ID, currency and optional event-level attribution parameters. The extraction aggregates per event and does not multiply event rows. |
| `traffic_source.source/medium/name` | RECORD of STRING | First-user acquisition inferred from the export's acquisition record. |
| `device.category`, `geo.country` | STRING | Device and country of the event. |
| `ecommerce.transaction_id` | STRING | Order deduplication key, subject to owner and amount consistency. |
| `ecommerce.purchase_revenue`, `ecommerce.purchase_revenue_in_usd` | FLOAT | Raw purchase amount and Google-converted USD amount. The raw value is used for quality checks. |
| `items[].item_id/item_name/item_category` | REPEATED RECORD | Item keys and category on purchases. |
| `items[].quantity/item_revenue_in_usd` | INTEGER/FLOAT | Item quantities and observed gross USD line value. |

The sample contains obfuscation artifacts. `<Other>`, empty strings, `(not set)` and the string `null` are normalized as unknown in the fields used for identity or segmentation. Placeholder or absent attribution stays unknown. Signature collisions are diagnostic because a timestamp and bundle can be shared by legitimate events. Google states the sample differs from the GA demo account.

Access is public to authenticated BigQuery users, subject to Google Cloud terms, IAM and query quotas. Google hosts the source data. Use a billing-disabled Sandbox for this case. The documentation footer's licenses cover documentation and example code, so review any dataset-specific terms in the listing before redistribution. This repository keeps query definitions and locally reviewed aggregates only. [Google Cloud terms](https://cloud.google.com/terms) · [Sample in BigQuery](https://console.cloud.google.com/bigquery?p=bigquery-public-data&d=ga4_obfuscated_sample_ecommerce&page=dataset)
