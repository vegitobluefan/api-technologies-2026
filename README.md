# Платформа данных по юридическим лицам

**СПАРК → история изменений → банковская витрина → REST API.** Проект ДЗ 4 отвечает на три вопроса по ИНН юридического лица. Что известно о компании? Кто входит в её группу и кто уже обслуживается в банке? Какую вероятность стать клиентом даёт модель?

[Полный прогон](#полный-прогон) · [Запуск с учебными сервисами](#запуск) · [Примеры API](#примеры-api) · [Архитектура](#архитектура) · [Приёмка](#проверка-перед-сдачей) · [Диагностика](#диагностика)

## Полный прогон

Для проверки на новом компьютере начните с локального сценария. Он поднимает настоящие PostgreSQL, Kafka, модель и прикладные сервисы. Внешние СПАРК и АБС заменяет [тестовый сервер](scripts/verify/fixture.py) с тремя компаниями. Ключи команды и рабочий `.env` для этого сценария не нужны.

1. Запустите Docker Desktop в режиме Linux-контейнеров или Docker Engine с Compose. Проверьте версии из корня репозитория.

   ```sh
   docker version
   docker compose version
   python --version
   go version
   ```

   Нужны работающий Docker Server, Compose 2.20+, Python 3.11+ и Go 1.24+. Если команда Python называется `python3`, используйте её во всех примерах. Для первой сборки нужен доступ к реестрам образов и пакетов.

2. Положите выданную модель в `models/company-scoring-v1.dill`. Используйте только доверенный файл курса. Модель и секреты исключены из Git. Для просмотра PNG после клонирования с Git LFS выполните `git lfs pull`.

3. Выполните в PowerShell или Bash одну команду.

   ```sh
   python scripts/verify/run.py 99_run_all
   ```

   **Сценарий пересоздаёт тома тестового проекта `apiuniv-verify`.** Если нужно сохранить предыдущий тестовый стенд, до запуска задайте `$env:VERIFY_PORT_OFFSET = '2100'` в PowerShell или `export VERIFY_PORT_OFFSET=2100` в Bash. Новый проект получит суффикс `-2100`, Gateway будет на порту 20100 вместо 18000. Рабочий стек использует отдельные тома.

| Шаг | Что подтверждает успешный результат |
|---|---|
| `00_preflight` | Доступны Docker, Compose, Go, локальная модель и порты |
| `05_no_redis` | Redis отсутствует, два чтения дают `MISS`, новый адрес виден после синхронизации |
| `10_up` | Чистый стенд с кэшем загрузил 3 компании, 1 клиента банка и 3 ключа. Отвечают Gateway, Publisher и gRPC |
| `20_lint_unit` | Ruff, тесты Python, `go vet` и `go test` завершились успешно |
| `30_integration` | Миграции и тесты с реальными PostgreSQL и Redis прошли в отдельной БД |
| `40_e2e` | Совпадают прогнозы Gateway и gRPC, роли в группе и интервалы истории. Дубли не создают событие, аудит учитывает отмену Kafka-транзакции |
| `50_chaos` | После поочерёдной остановки Redis, Kafka и PostgreSQL восстанавливаются кэш, доставка событий и чтение |

Ожидайте семь `PASS` и код выхода 0. Сводка и логи каждого шага находятся в `reports/verify-*/`. При ошибке откройте лог первого упавшего шага. Для диагностики стенд остаётся запущенным. [Порты, зависимости этапов и повторный запуск](docs/VERIFY.md).

Для демонстрации без доступа к курсу выполните дополнительный шаг **до остановки стенда**. Нужны Bash и curl, на Windows подходит Git for Windows.

```sh
python scripts/verify/run.py 60_demo
```

Команда запускает тот же `demo.sh --acceptance` со счётчиками тестового набора и независимым эталоном четырёх интервалов. Третья компания не входит в группу. Результат появится в `reports/apiuniv-verify-demo.json` или в файле с суффиксом проекта при смещении портов. Этот шаг не входит в семь обязательных проверок.

После успешного прогона можно запросить карточку тестовой компании. Здесь и далее в примерах с `curl` на Windows используйте `curl.exe`.

```sh
curl -i -H "Authorization: Bearer verify-local-token" http://127.0.0.1:18000/v1/companies/9960000001
```

Когда тестовые данные больше не нужны, выполните в той же консоли с тем же смещением портов.

```sh
python scripts/verify/run.py teardown
```

## Запуск

### 1. Настройте доступ к учебным источникам

Для обычного запуска нужны Docker с Compose, реквизиты команды и модель. Создайте `.env` один раз, сохранив существующие настройки.

```powershell
# PowerShell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

```bash
# Bash
test -f .env || cp .env.example .env
```

- В [шаблоне](.env.example) уже есть URL СПАРК и АБС. Укажите `SPARK_LOGIN`, `SPARK_PASSWORD` для SOAP и `TEAM_API_KEY` для АБС. Оставьте `LOADER_DRY_RUN=false` для записи в PostgreSQL.
- Задайте собственный `GATEWAY_TOKEN`. Для доступа только с этого компьютера добавьте `GATEWAY_HOST_BIND=127.0.0.1`. По умолчанию порт 8000 опубликован на всех интерфейсах.
- Положите файл в `models/company-scoring-v1.dill` или укажите доверенный `MODEL_URL`. При необходимости добавьте `MODEL_TOKEN` и выданную контрольную сумму `MODEL_SHA256`. Локальный файл имеет приоритет.
- Redis по умолчанию **отключён**. Для обычной демонстрации ничего включать не нужно. Если изменили параметры PostgreSQL, синхронизируйте их с `DATABASE_URL`.

### 2. Соберите и запустите

```sh
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps -a
```

На новом томе PostgreSQL применяет [миграции](db/migrations) по порядку. На существующем томе сначала [проверьте схему и примените недостающие миграции](docs/LOCAL-RUNBOOK.md#2-поднять-контейнеры). Инициализатор `kafka-topics` должен завершиться с кодом 0. Постоянно работает `event-publisher`. Обработчик аудита запускается отдельно.

### 3. Дождитесь данных

```sh
curl -fsS http://127.0.0.1:8003/status
curl -fsS http://127.0.0.1:8001/status
```

`/health` показывает, отвечает ли процесс. На первичной загрузке смотрите `progress` Loader. Для чтения нужны `initial_done=true`, `dry_run=false`, `ready=true` у Enrichment, совпадающие ненулевые `companies` и согласованные `last_sync_at`. При выключенном кэше нормальны `redis_enabled=false` и `redis_keys=null`. Ошибки видны в `last_error`.

```sh
python scripts/check_project.py --inn 0201141964
```

Подставьте существующий десятизначный ИНН из своего набора. Проверка читает токен из окружения или `.env`, вызывает все HTTP-сервисы, проверяет БД, топики, outbox, Publisher и gRPC. Опция `--http-only` пропускает Docker. Опция `--sync` запускает новый инкремент и ждёт обновления витрины. Итог находится в `project-check.log`. В нём есть тела ответов, проверьте содержимое перед передачей лога.

## Примеры API

Задайте в текущей консоли тот же токен, что в `.env`. В PowerShell используйте `$env:GATEWAY_TOKEN` и подставляйте его в заголовок вместо `$GATEWAY_TOKEN` из Bash.

```bash
read -rs -p 'Токен Gateway: ' GATEWAY_TOKEN && export GATEWAY_TOKEN
base=http://127.0.0.1:8000/v1/companies/0201141964
curl -i -H "Authorization: Bearer $GATEWAY_TOKEN" -H "X-Request-Id: demo-01" "$base"
curl -fsS -H "Authorization: Bearer $GATEWAY_TOKEN" "$base/group"
curl -fsS -H "Authorization: Bearer $GATEWAY_TOKEN" "$base/group?onlyBankClients=true"
curl -fsS -H "Authorization: Bearer $GATEWAY_TOKEN" "$base/scoring"
```

```powershell
$token = Read-Host 'Токен Gateway'
$headers = @{ Authorization = "Bearer $token" }
$base = 'http://127.0.0.1:8000/v1/companies/0201141964'
Invoke-RestMethod $base -Headers $headers
Invoke-RestMethod "$base/group?onlyBankClients=true" -Headers $headers
Invoke-RestMethod "$base/scoring" -Headers $headers
```

Карточка содержит реквизиты, признак `isBankClient` и момент сборки `dataAsOf`. У компании без группы список `members` пуст. Фильтр оставляет только клиентов банка. Скоринг возвращает `probability` от 0 до 1, `modelVersion`, `scoredAt` и `dataAsOf`. ИНН передавайте строкой с ведущими нулями.

Для истории и ручной синхронизации используйте локальные диагностические порты. `POST /sync` изменяет данные, при повторе того же отчёта ожидается `created=0`.

```sh
curl -fsS -X POST http://127.0.0.1:8003/sync
curl -fsS http://127.0.0.1:8001/v1/internal/companies/0201141964/history
```

## Архитектура

[Контекст системы](architecture/context.png) · [Исходник контекста](architecture/context.mmd) · [Схема контейнеров в полном размере](architecture/container.png) · [Исходник контейнеров](architecture/container.mmd)

![Контейнеры платформы, источники данных, REST, gRPC и Kafka](architecture/container.png)

### Как данные попадают в витрину

```mermaid
sequenceDiagram
    autonumber
    participant L as Loader
    participant S as СПАРК
    participant P as PostgreSQL
    participant E as Enrichment
    participant A as АБС
    L->>S: Authenticate
    alt Первая загрузка
        L->>S: GetCompanyList по страницам
    else Расписание или POST /sync
        L->>S: GetChangedCompanies с last_sync_at
    end
    loop Для каждого ИНН
        L->>S: GetCompanyShortReport
        opt Компания входит в группу
            L->>S: GetCompanyGroup
        end
        L->>P: Проверить дату и атрибуты, сохранить версию
    end
    L->>P: Зафиксировать маркер успешного прохода
    E->>P: Прочитать маркер и текущие ИНН
    E->>A: Проверить клиентов пакетами
    alt Все статусы подтверждены
        E->>P: Обновить bank_clients и собрать company_snapshot
        E->>E: Отметить готовность после обязательных шагов
    else Ответ неполный
        E->>E: Сохранить прежнюю витрину и повторить запрос
    end
```

Loader запоминает **начало** успешного запроса изменений. Если источник изменился во время обработки, следующий проход снова захватит это окно. Ошибка загрузки оставляет прежний маркер. Запись обрабатывается в транзакции по ИНН, поэтому повторное получение уже сохранённых атрибутов не создаёт дубликат.

### История и связи таблиц

```mermaid
flowchart TB
    V[("company_versions<br/>история по ИНН")]
    G[("company_groups<br/>название группы")]
    B[("bank_clients<br/>статус и время проверки")]
    M[("load_state<br/>маркеры загрузки")]
    O[("company_outbox<br/>события изменений")]
    S[("company_snapshot<br/>одна строка на ИНН")]
    V -->|is_current| S
    G -->|group_id| S
    B -->|inn| S
    V -->|новая версия существующей компании| O
    M -.->|запуск пересборки| S
    S --> C[Client Info]
    S --> R[Group Companies]
    S --> P[Scoring]
    classDef store fill:#e1f3eb,stroke:#36755c,color:#143629
    class V,G,B,M,O,S store
```

Стрелки показывают зависимости данных. В [схеме PostgreSQL](db/migrations/001_init.sql) частичный уникальный индекс разрешает одну текущую версию на ИНН. Для новой версии старая строка получает `valid_to`, равный `valid_from` следующей. Интервал включает левую границу и исключает правую. Отчёт старше текущего `valid_from` отбрасывается до обновления названия группы.

Например, у `9960000001` из фикстуры адрес меняется 3 января. История сохраняет обе строки, а в карточке виден только актуальный адрес.

```mermaid
flowchart LR
    A["02.01.2026<br/>Initial address"] -->|03.01.2026| B["Changed address<br/>текущая версия"]
    B -->|повтор тех же данных| C["Версий по-прежнему 2"]
    C -->|отчёт от 01.01.2026| D["Старый отчёт отклонён<br/>адрес сохранён"]
```

### Карточка и группа

```mermaid
sequenceDiagram
    participant U as Клиент
    participant G as Gateway
    participant C as Client Info
    participant P as PostgreSQL
    participant R as Redis
    U->>G: GET /v1/companies/{inn} + Bearer
    G->>G: Проверить токен и формат ИНН
    G->>C: GET с X-Request-Id
    opt REDIS_ENABLED=true
        C->>R: GET company:{inn}
        R-->>C: Карточка с версией либо промах
    end
    opt Есть карточка в кэше
        C->>P: Сверить data_as_of
        P-->>C: Версия витрины
    end
    alt Версия совпала
        C-->>G: 200 и X-Cache HIT
    else Кэш отключён, недоступен или версия устарела
        C->>P: Прочитать company_snapshot
        C-->>G: 200 и X-Cache MISS либо 404
    end
    G-->>U: Ответ с X-Request-Id
```

Даже при `HIT` сервис проверяет версию в PostgreSQL. Поэтому остановка БД не позволяет обслуживать запросы из потенциально устаревшего кэша. Group Companies читает компанию и участников группы в одной транзакции `REPEATABLE READ`, сортирует участников по ИНН и применяет фильтр клиентов банка.

### От запроса до прогноза

```mermaid
sequenceDiagram
    participant G as Gateway
    participant S as Scoring
    participant P as PostgreSQL
    participant M as ML Model
    G->>S: GET /v1/companies/{inn}/scoring
    S->>P: Компания и участники группы из витрины
    P-->>S: Данные и data_as_of
    S->>S: Собрать 3 числовых и 2 категориальных признака
    S->>M: gRPC Predict по scoring.proto
    M->>M: Упорядочить признаки и вызвать predict_proba
    M-->>S: score и версия модели
    S-->>G: probability, modelVersion, scoredAt, dataAsOf
```

[Расчёт признаков](services/scoring/app/features.py) учитывает возраст в полных месяцах, код ОКВЭД, статус, размер группы и число **других** клиентов банка в ней. В размер группы входит сама компания. При отсутствии группы оба счётчика равны нулю, при отсутствии ОКВЭД передаётся `UNKNOWN`. По умолчанию возраст считается на текущую дату UTC. `SCORING_AS_OF=data_as_of` переключает расчёт на дату витрины.

### Доставка изменений и аудит

```mermaid
flowchart TB
    L[Loader] --> T["Транзакция PostgreSQL<br/>закрыть старую версию и вставить новую"]
    T --> O[("company_outbox<br/>published_at IS NULL")]
    O --> P[Go Publisher]
    P -->|публикация| K[["Kafka · company.changes"]]
    K -->|подтверждение брокера| A["Publisher записывает published_at"]
    P -.->|нет подтверждения| O
    K --> X["Go Processor<br/>одна запись за запуск"]
    X --> Y["Транзакция Kafka<br/>аудит и входной offset"]
    Y -->|commit| Z[["Kafka · company.audit"]]
    Y -.->|abort| W["Offset не изменился<br/>запись доступна повторно"]
```

Первичная вставка компании не порождает событие. При изменении существующей компании версия и запись outbox фиксируются вместе. Между подтверждением Kafka и отметкой в PostgreSQL возможен сбой, поэтому доставка допускает повтор. Потребители могут распознавать дубли по `event_id`. Для проверки аудита при наличии нового события выполните `go -C services/company-events run ./cmd/processor`. [Команды чтения топиков и проверки отмены транзакции](services/company-events/README.md).

## Контракты

| Компонент | Порт на хосте | Назначение |
|---|---:|---|
| [Gateway](contracts/api-gateway/openapi.yaml) | 8000 | Внешний REST, Bearer, проверка ИНН и идентификатор запроса |
| [Enrichment](services/enrichment/app) | 8001 | Готовность витрины и внутренняя история |
| [Scoring](contracts/scoring-service/openapi.yaml) | 8002 | Расчёт признаков и обращение к модели |
| [Loader](services/loader/README.md) | 8003 | Загрузка, синхронизация, статус и метрики |
| [Client Info](contracts/client-info-service/openapi.yaml) | 8004 | Карточка и заголовок `X-Cache` |
| [Group Companies](contracts/group-companies-service/openapi.yaml) | 8005 | Группа и фильтр клиентов |
| [ML Model](proto/scoring.proto) | 50051 | gRPC `GetInfo` и `Predict` |
| PostgreSQL / Kafka / опциональный Redis | 5432 / 29092 / 6379 | Локальная диагностика хранилищ и брокера |

Из контейнеров сервисы обращаются друг к другу по DNS-именам Compose. Например, брокер доступен как `kafka:9092`, модель как `ml-model:50051`. Локальные REST-порты 8001–8005 предназначены для диагностики и обходят авторизацию Gateway. Действующий контракт модели — [Protobuf](proto/scoring.proto). Файл [OpenAPI модели](contracts/ml-model/openapi.yaml) относится к этапу проектирования.

[Форматы данных и ошибок](docs/CONTRACTS.md) · [Изменения относительно ДЗ 1–2](docs/CHANGES-hw4.md) · [Проектирование API](api-design.md) · [Соответствие требованиям](docs/README.sections.md)

## Проверка перед сдачей

**Выберите подходящий набор данных.** Для чистого локального стенда с тремя ИНН используйте [полный прогон](#полный-прогон) и `60_demo`. Для проверки запущенного учебного стенда достаточно `python scripts/check_project.py --inn 0201141964`. Сценарий ниже рассчитан на учебный набор с историей изменений.

### Демонстрация на данных курса

1. Убедитесь, что есть компания с двумя версиями, непустая группа и три разных ИНН для скоринга. В [демо](scripts/demo.sh) по умолчанию используются `changed_inns` Loader. Если изменений мало, задайте `DEMO_HISTORY_INN`, `DEMO_COMPANY_INN`, `DEMO_GROUP_INN` и `DEMO_SCORING_INNS` (три ИНН через пробел). Первичный запуск без изменений не даёт материала для сравнения версий.
2. В Bash экспортируйте `GATEWAY_TOKEN` как в [примерах API](#примеры-api). Выполните `bash scripts/smoke.sh`, затем `bash scripts/demo.sh`. Демо вызывает `POST /sync`, ждёт актуальную витрину, сравнивает два чтения карточки, проверяет 404, группу, фильтр, историю и три прогноза. Итог записывается в `demo-result.json`. Для выбора Python задайте `DEMO_PYTHON`.
3. Для строгой проверки используйте отдельный чистый стенд курса. Возьмите `initialLoadedAt` и `lastSyncAt` из результата демо. Подготовьте эталон в каталоге `external-services` ветки `infra/external-services` с установленными зависимостями. Окно должно включать изменения адреса или группы, чтобы в `scd2_demo` была история.

```bash
# В корне проекта, после обычного демо
export INITIAL_LOADED_AT=$(python -c 'import json; print(json.load(open("demo-result.json"))["initialLoadedAt"])')
export CHECK_AT=$(python -c 'import json; print(json.load(open("demo-result.json"))["lastSyncAt"])')
export DEMO_EXPECTED_SPARK="$HOME/expected-spark.json"

# В каталоге external-services в этой же консоли
python -m tools.expected spark --at "$CHECK_AT" --since "$INITIAL_LOADED_AT" > "$DEMO_EXPECTED_SPARK"

# Снова в корне проекта
bash scripts/demo.sh --acceptance
```

Строгий режим проверяет **1000 компаний, 73 группы и 451 клиента банка**, число новых версий и интервалы SCD2. Он запускает ещё одну синхронизацию. Если за это время источник изменился, пересчитайте эталон для нового окна. Контрольный прогон на локальной копии учебных моков за 18–19 ноября 2026 года дал 24 новые версии. Это результат конкретного окна, подробности в [отчёте](reports/final.md).

Для отдельной сверки с файлом модели используйте [check_scoring.py](scripts/check_scoring.py) с тремя реальными ИНН как аргументами. В отдельном Python-окружении установите зависимости `python -m pip install -r services/ml-model/requirements.txt "psycopg[binary]"`. Передайте через окружение `DATABASE_URL` с адресом БД на хосте, `GATEWAY_TOKEN` и тот же `SCORING_AS_OF`, что у Scoring.

### Мониторинг и дополнительный режим кэша

```sh
docker compose -f docker-compose.yml -f compose.monitoring.yml up -d --wait
python scripts/check_project.py --inn 0201141964 --monitoring
```

В [Prometheus](http://127.0.0.1:9090/targets) дождитесь состояния `UP` у Loader. В [Grafana](http://127.0.0.1:3000) откройте дашборд «СПАРК · Loader». [Описание метрик](services/loader/README.md#мониторинг).

Чтобы отдельно проверить кэш, установите `REDIS_ENABLED=true` в `.env` и выполните `docker compose --profile redis up -d --build --wait`. При готовой витрине повторное чтение должно вернуть `HIT`. Для возврата к обычному запуску задайте `REDIS_ENABLED=false`, выполните `docker compose up -d --wait`, затем `docker compose --profile redis stop redis`.

## Диагностика

| Симптом | Что проверить |
|---|---|
| Контейнеры запущены, карточка ещё не найдена | Сравните `/status` Loader и Enrichment. Посмотрите `docker compose logs --tail=80 loader enrichment`. Проверьте авторизацию СПАРК, ключ АБС, прогресс и `dry_run` |
| `400`, `401`, `404` | Проверьте 10 цифр ИНН, Bearer-токен и наличие компании в витрине соответственно |
| `503` или `504` | Найдите `X-Request-Id` в логах Gateway и внутреннего HTTP-сервиса. Проверьте БД и `docker compose logs --tail=80 scoring ml-model`. Бюджет Gateway по умолчанию 0,9 с, gRPC модели — 0,6 с |
| Не стартует модель | Проверьте путь, доступность файла, его контрольную сумму и `MODEL_URL`. Для локального полного прогона нужен именно файл |
| Растёт outbox | Проверьте `docker compose logs --tail=80 event-publisher kafka kafka-topics`, наличие миграции 002 и возраст недоставленных событий |
| Витрина отстаёт | Сравните `last_sync_at`, `companies` и `last_error`. При неполном ответе АБС предыдущий срез остаётся доступным до успешной пересборки |

Для остановки с сохранением данных используйте `docker compose down`. С мониторингом выполните `docker compose -f docker-compose.yml -f compose.monitoring.yml --profile redis down`. Для обычного стека с кэшем используйте `docker compose --profile redis down`. Ключ `--volumes` удаляет данные проекта.

[Подробный локальный запуск и миграции](docs/LOCAL-RUNBOOK.md) · [Чек-лист ТЗ](docs/TechSpec.md#8-что-проверить-перед-сдачей) · [CI](.github/workflows/ci.yml)

## Команда

| Участник | Компонент |
|---|---|
| Аринов Данияр | Loader, Kafka, инфраструктура и интеграция |
| Керсуов Артём | SCD2, Enrichment и витрина |
| Ракитин Савелий | Gateway и Client Info |
| Салтыков Фёдор | Scoring и ML Model |
| Васильев Павел | Group Companies и документация |

[Порядок работы](docs/WORKFLOW.md)
