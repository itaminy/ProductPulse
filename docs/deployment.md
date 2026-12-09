# Локальный запуск ProductPulse

## Windows

1. В диспетчере задач откройте **Производительность → ЦП** и проверьте состояние виртуализации. При необходимости включите Intel VT-x или AMD‑V/SVM в UEFI.
2. Убедитесь, что Windows соответствует [требованиям Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/). В PowerShell с правами администратора выполните `wsl --install --no-distribution`, перезагрузитесь по запросу, затем выполните `wsl --update` и `wsl --version`. Для Docker Desktop требуется WSL 2. [Руководство Docker по WSL](https://docs.docker.com/desktop/features/wsl/).
3. Скачайте Docker Desktop с официальной страницы, выберите движок WSL 2 и запустите Desktop. В обычном PowerShell проверьте `docker version` с выводом Client и Server, `docker compose version` и `docker run --rm hello-world`.
4. Для приложения достаточно Docker Compose v2, а для параллельного запуска Airflow выделите Docker не менее 8 ГБ памяти. Для Full учитывайте место для исходников, базы, индексов, образов и временных файлов. Локальные замеры приведены в [performance.md](performance.md).

## Запуск

Создайте `.env` копированием `.env.example` при отсутствии файла. Укажите собственный `POSTGRES_PASSWORD` и `COMPOSE_DATABASE_URL` формата `postgresql+psycopg://productpulse:ENCODED_PASSWORD@postgres:5432/productpulse`. Пароль в URL кодируется как компонент URI. `DATABASE_URL` предназначен для клиентских команд вне Compose, а `COMPOSE_DATABASE_URL` читают контейнеры. `APP_PORT` по умолчанию 8080. В браузере откройте **http://127.0.0.1:8080**.

```powershell
docker compose config --quiet
docker compose up -d --build --wait
docker compose --profile demo run --rm demo
docker compose ps -a
```

PostgreSQL ждёт healthcheck, затем отдельный контейнер выполняет `alembic upgrade head`. Backend запускается после успешной миграции, а frontend после `/ready`. При обновлении схемы сначала обновите образ, затем повторите запуск через Compose. `docker compose logs migrations backend` показывает диагностику. `docker compose exec backend python -m alembic current` показывает текущую ревизию. Расширение `-f compose.yaml -f compose.host.yaml` добавляет только loopback-доступ для локального Python. При стандартном запуске PostgreSQL доступен внутри сети Compose.

## Датасеты

По умолчанию одноразовый сервис использует Small. При наличии `data/raw/<size>/clean/manifest.json` он проверяет и использует существующий Parquet. Генерация использует seed 42, выполняется только для отсутствующего каталога и публикует его после завершения. На Linux выдайте UID или GID 50000 право записи в `data/raw` при необходимости генерации. Для уже готового набора достаточно прав чтения.

Для перехода на другой объём используйте отдельный Compose project и отдельный порт. Каждый проект получает собственный volume PostgreSQL. Demo блокирует несовместимый манифест под блокировкой ETL и разрешает точный replay.

```powershell
$env:DEMO_SIZE = 'medium' # или full
$env:APP_PORT = '8082'
docker compose -p productpulse-medium up -d --build --wait
docker compose -p productpulse-medium --profile demo run --rm demo
docker compose -p productpulse-medium down
Remove-Item Env:DEMO_SIZE,Env:APP_PORT
```

Для остановки стандартного проекта используйте `docker compose stop` или `docker compose down`. Именованные volumes сохраняются. При включённом Airflow используйте тот же набор файлов Compose и профилей для остановки.

Стандартный тайм-аут SQL в API составляет 15 секунд. Для локального стенда Full укажите `DB_STATEMENT_TIMEOUT_MS=60000` в окружении Compose и пересоздайте backend. Nginx ждёт данные от API до 65 секунд между операциями чтения. Расход памяти и результаты тяжёлых запросов описаны в [performance.md](performance.md#повторная-диагностика-full).

## Резервная копия и восстановление

Команда создаёт архив в контейнере, затем `docker compose cp` переносит его без текстового перекодирования PowerShell. Поместите копию в защищённое хранилище по правилам вашего окружения.

```powershell
New-Item -ItemType Directory .tmp-db -Force | Out-Null
docker compose exec -T postgres sh -c 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB" -f /tmp/productpulse.dump'
docker compose cp postgres:/tmp/productpulse.dump ./.tmp-db/productpulse.dump
```

Для проверки восстановления создайте отдельный Compose project, стартуйте только PostgreSQL, скопируйте архив и восстановите в пустую базу. Запустите миграции и приложение после успешного восстановления.

```powershell
docker compose -p productpulse-restore up -d --wait postgres
docker compose -p productpulse-restore cp ./.tmp-db/productpulse.dump postgres:/tmp/productpulse.dump
docker compose -p productpulse-restore exec -T postgres sh -c 'pg_restore --exit-on-error --no-owner -U "$POSTGRES_USER" -d "$POSTGRES_DB" /tmp/productpulse.dump'
```

## Граница развёртывания

Compose предназначен для локального портфолио. Публикация потребует TLS, пользовательской аутентификации, отдельных ролей чтения и записи PostgreSQL, внешнего хранилища секретов, регулярной проверки резервных копий и контроля ресурсов. GitHub Actions собирает образы и проверяет запуск на временном runner. [CI](ci_cd.md) · [Airflow](airflow.md).
