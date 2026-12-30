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

Swagger: `http://localhost:8082/docs`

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

- API: `http://localhost:8082`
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

## Лабораторная работа №3. Apache Airflow

### Запуск

```bash
make run
make airflow-wait
make setup
```

Airflow доступен на `http://localhost:8081`, вход `admin/admin`.
Порт, вход и параметры базы метаданных задаются в `.env.local`. На старте
из этого же файла собирается подключение `energosbyt_ch` к ClickHouse.
После загрузки данных снимите паузу с `energosbyt_billing`. DAG запускается
11-го числа каждого месяца в 03:00 по мск. Месяц витрины берётся из
`data_interval_start`. Например, ручной запуск с датой `2023-12-15 00:00`
берёт интервал с 11 ноября по 11 декабря и обрабатывает счета ноября,
срок оплаты которых приходится на декабрь.

### Витрина и карантин

| Таблица | Партиция | Ключ сортировки |
| --- | --- | --- |
| `mart_billing` | Месяц витрины | `realty_id` для поиска объекта внутри месяца |
| `bad_payments` | Месяц счёта по сроку оплаты | `(realty_id, invoice_deadline, created_at)` для разбора платежей объекта в порядке их поступления |

Витрина хранит одну строку на объект за месяц. Проверка сверяет число строк
витрины с числом счетов месяца и сравнивает суммы начислений. Платёж учитывается,
если в фактах есть счёт с тем же объектом и сроком оплаты. Сироты уходят в карантин.
Повторная обработка месяца заменяет его партицию витрины, а ветка
`quarantine` заменяет партицию карантина за этот месяц.

### Результаты проверки

Прогоны `energosbyt_billing` запускались через REST API, статусы задач
проверялись в Grid. Для повторов использовался `Clear` всего прогона.
Перед первым прогоном в факт добавлены два платежа по одному ноябрьскому
счёту на общую сумму 150 000 копеек.

- Прогон с логической датой `2023-12-15 00:00` завершился успешно. Сработали
  `publish` и `summary`, ветка `quarantine` была пропущена. В партиции
  `202311` было 1 000 строк, начислено 104 400 000 копеек, собрано 150 000.
- Бэкфилл с датами `2024-01-15 00:00` и `2024-02-15 00:00` добавил
  партиции `202312` и `202401`. В каждой было 1 000 строк и
  107 880 000 копеек начислений. Ноябрьская партиция сохранилась.
- После `Clear` ноября снова сработала ветка `publish`. Число строк и
  суммы во всех трёх партициях совпали с результатом до повтора.
- После `make demo-orphan` и `Clear` ноября сработали `quarantine` и
  `summary`, ветка `publish` была пропущена. В карантине появился один
  платёж объекта `999999` на 10 000 копеек. Ещё один повтор сохранил
  одну запись в карантине и те же суммы витрины. `make demo-fix` удалил
  тестовый платёж из факта и карантина.
- После удаления фильтра месяца из выборки счетов `validate_billing`
  завершилась ошибкой после двух ретраев. В логе сумма витрины составила
  3 901 680 000 копеек при 104 400 000 копеек по счетам ноября. После
  восстановления фильтра и `Clear` прогон снова прошёл с исходными суммами.

Суммы витрины и записи карантина сверялись в ClickHouse:

```sql
SELECT billing_month, count(), sum(charged), sum(paid)
FROM energosbyt.mart_billing_dist
GROUP BY billing_month
ORDER BY billing_month;

SELECT * FROM energosbyt.bad_payments_dist;
```
