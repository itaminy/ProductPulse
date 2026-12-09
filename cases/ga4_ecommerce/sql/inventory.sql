SELECT table_name, creation_time
FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.INFORMATION_SCHEMA.TABLES`
WHERE REGEXP_CONTAINS(table_name, r'^events_[0-9]{8}$')
ORDER BY table_name
