# GitHub Actions

| Workflow | Что проверяет | Диагностика |
| --- | --- | --- |
| Backend CI | CPython 3.12, PostgreSQL, отдельные тестовые базы, Alembic upgrade/check/downgrade, Pytest, coverage и аудит Python runtime | JUnit и coverage XML |
| Frontend CI | Node 24, npm ci, ESLint, TypeScript, Vitest, сборка Vite и production npm audit | JUnit и отчёт покрытия |
| E2E CI | PostgreSQL и Small для smoke, Medium для регрессионных проверок с точными ожидаемыми числами, FastAPI и Chromium | Playwright HTML, трассы, синтетические скриншоты и журналы API при сбое |
| Compose smoke | Валидация основного и Airflow-профилей, сборка backend и frontend, Python 3.12.12 в контейнере, миграции, загрузка и replay Small, SPA/API/экспорт, сравнение числа пользователей, событий и ETL-запусков до и после рестарта | Журналы Compose при сбое |

Workflows запускаются на push и pull request, используют `contents: read`, checkout без сохранённых credentials и полные SHA GitHub Actions. Пароль CI используется лишь внутри одноразового PostgreSQL runner. В артефакты попадают только выбранные отчёты, сгенерированные на синтетическом наборе, со сроком хранения семь дней. Контейнеры собираются локально на runner. Публикация в registry и внешнее развёртывание требуют отдельной настройки.

Локально файлы проверяются `actionlint`. Проверки команд можно воспроизвести по соответствующему workflow. На первом коммите GitHub успешно выполнил Backend CI, E2E CI и Compose smoke. Frontend CI обнаружил уязвимости React Router в production-зависимостях. Для исправления `react-router-dom` и транзитивный `react-router` обновлены до 7.18.7. Текущие результаты доступны в GitHub Actions. [Запуски CI](https://github.com/itaminy/ProductPulse/actions) · [Тестирование](testing.md) · [Развёртывание](deployment.md).

Заключительный аудит обновил инструменты разработки и тестирования. Локальные `npm audit --omit=dev` и `npm audit --include=dev` вернули ноль находок на 9 декабря 2026 года. Production-аудит в workflow сохранил исходный порог `high`. [Цепочки и применимость](security.md#заключительная-проверка-npm-9-декабря-2026-года).
