# GitHub Actions

| Workflow | Что проверяет | Диагностика |
| --- | --- | --- |
| Backend CI | CPython 3.12, PostgreSQL, отдельные тестовые базы, Alembic upgrade/check/downgrade, Pytest, coverage и аудит Python runtime | JUnit и coverage XML |
| Frontend CI | Node 24, npm ci, ESLint, TypeScript, Vitest, сборка Vite и production npm audit | JUnit и отчёт покрытия |
| E2E CI | PostgreSQL и Small для smoke, Medium для регрессионных проверок с точными ожидаемыми числами, FastAPI и Chromium | Playwright HTML, трассы, синтетические скриншоты и журналы API при сбое |
| Compose smoke | Валидация основного и Airflow-профилей, сборка backend и frontend, Python 3.12.12 в контейнере, миграции, загрузка и replay Small, SPA/API/экспорт, сравнение числа пользователей, событий и ETL-запусков до и после рестарта | Журналы Compose при сбое |

Workflows запускаются на push и pull request, используют `contents: read`, checkout без сохранённых credentials и полные SHA GitHub Actions. Пароль CI используется лишь внутри одноразового PostgreSQL runner. В артефакты попадают только выбранные отчёты, сгенерированные на синтетическом наборе, со сроком хранения семь дней. Контейнеры собираются локально на runner. Публикация в registry и внешнее развёртывание требуют отдельной настройки.

Локально файлы проверяются `actionlint`. Проверки команд можно воспроизвести по соответствующему workflow. Фактический GitHub Actions run появится после публикации репозитория. [Тестирование](testing.md) · [Развёртывание](deployment.md).
