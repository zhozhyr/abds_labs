[![labs](https://github.com/zhozhyr/abds_labs/actions/workflows/energosbyt.lab.yml/badge.svg)](https://github.com/zhozhyr/abds_labs/actions/workflows/energosbyt.lab.yml)

## Лабораторная работа №1. SCD в ClickHouse

### Запуск

Команды:

- `make gen` - создать CSV в `data/`
- `make load` - загрузить CSV в ClickHouse
- `make run` - запустить сервис
- `make setup` - создать схему, сгенерировать и загрузить данные
- `make teardown` - удалить базу `energosbyt`
- `make check` - запустить Ruff, mypy и pytest

`make load` очищает таблицы перед загрузкой, поэтому повторный запуск не создаёт дубли.

Swagger: `http://localhost:8081/docs`

Postman: [`api/energosbyt.postman_collection.json`](api/energosbyt.postman_collection.json)

SQL-сценарии SCD: [`docs/scd-scenarios.md`](docs/scd-scenarios.md)

### Ключи сортировки и партиционирование

| Таблица | `ORDER BY` | `PARTITION BY` | Причина |
| --- | --- | --- | --- |
| `dim_realty` | `id` | - | поиск объекта по идентификатору |
| `dim_gauges` | `id` | - | поиск счётчика по идентификатору |
| `dim_tariffs` | `(id, valid_from)` | - | хранение версий тарифа по началу интервала |
| `dim_users` | `id` | - | замена версии пользователя по `updated_at` |
| `fact_gauge_bindings` | `(realty_id, gauge_id, created_at)` | - | установка и аннулирование имеют одинаковый ключ |
| `fact_meter_readings` | `(realty_id, reading_date)` | `toYYYYMM(reading_date)` | корректировка заменяет показание за тот же день; запросы идут по периоду |
| `fact_invoice` | `(realty_id, created_at)` | `toYYYYMM(created_at)` | счета выбираются по объекту и сортируются по дате |

## Лабораторная работа №2. Кластер ClickHouse

Кластер состоит из трёх шардов по две реплики и трёх ClickHouse Keeper.
Показания и платежи поступают через Kafka.

### Запуск

```bash
make run
make setup
make streamer-start
```

Остановка:

```bash
make streamer-stop
make stop
```

Адреса сервисов:

- API: `http://localhost:8081`
- Kafka UI: `http://localhost:8080`
- Prometheus: `http://localhost:9090`
- Grafana: `http://localhost:3000`, логин и пароль `admin`

### Шардирование

Fact-таблицы распределяются по ключу `(realty_id - 1) % 3`, справочники — по
`(id - 1) % 3`. Для каждой локальной таблицы создана Distributed-обёртка с
суффиксом `_dist`.

Платежи хранятся в `fact_payments`, сортируются по
`(realty_id, invoice_deadline, created_at)` и разбиваются на партиции по месяцу
счёта.

### Проверка

Команды и результаты ручных сценариев: [`docs/lab2-scenarios.md`](docs/lab2-scenarios.md).
