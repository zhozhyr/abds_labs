Поднять сервисы, создать схему и запустить поток:

```bash
make run
make setup
make streamer-start
```

## Ключи и партиционирование

Fact-таблицы шардируются по `(realty_id - 1) % 3`, поэтому все данные одного
объекта попадают на один шард. Справочники шардируются по `(id - 1) % 3` для
равномерного распределения строк между тремя шардами.

Для `fact_meter_readings` ключ `(realty_id, reading_date)` позволяет заменять
показание за тот же день строкой с более поздним `created_at`. Партиционирование
по месяцу показания сокращает чтение при запросах за период.

Для `fact_payments` выбран ключ
`(realty_id, invoice_deadline, created_at)`: платежи одного объекта и счёта лежат
рядом, а несколько частичных платежей не схлопываются. Партиционирование по
месяцу `invoice_deadline` соответствует расчёту собираемости по месяцу счёта.

Остальные ключи сортировки и партиционирование описаны в основном README в
разделе лабораторной работы №1. При переходе на реплицируемые движки они не
изменились.

## Показание на нужном шарде

Контрольное показание для `realty_id = 1` отправляется в топик первого шарда:

```bash
docker compose --env-file .env.local exec -T energosbyt_kafka \
  kafka-console-producer --bootstrap-server localhost:9092 --topic gauges_shard1 <<'EOF'
{"realty_id":1,"user_id":1,"tariff_id":1,"gauge_id":1,"reading_date":"2026-10-01","day_kw":1250,"night_kw":300,"created_at":"2026-10-01 20:00:00"}
EOF
```

Проверка на всех репликах:

```bash
docker compose --env-file .env.local exec energosbyt_ch1 clickhouse-client --query "
SELECT hostName(), count()
FROM clusterAllReplicas('energosbyt', energosbyt.fact_meter_readings)
WHERE realty_id = 1
  AND reading_date = '2026-10-01'
  AND created_at = '2026-10-01 20:00:00'
GROUP BY hostName()
ORDER BY hostName()
"
```

Запрос возвращает строки только с `energosbyt_ch1` и `energosbyt_ch2`:
Kafka-таблица читает сообщение на первой реплике, после чего оно реплицируется
на вторую.

## Репликация внутри шардов

```bash
docker compose --env-file .env.local exec energosbyt_ch1 clickhouse-client --query "
SELECT hostName(), count()
FROM clusterAllReplicas('energosbyt', energosbyt.fact_meter_readings)
GROUP BY hostName()
ORDER BY hostName()
"
```

Количество строк совпадает у пар `energosbyt_ch1`/`energosbyt_ch2`,
`energosbyt_ch3`/`energosbyt_ch4` и `energosbyt_ch5`/`energosbyt_ch6`.

## Корректировка показания

В тот же топик отправляется показание с тем же ключом и более поздним
`created_at`:

```bash
docker compose --env-file .env.local exec -T energosbyt_kafka \
  kafka-console-producer --bootstrap-server localhost:9092 --topic gauges_shard1 <<'EOF'
{"realty_id":1,"user_id":1,"tariff_id":1,"gauge_id":1,"reading_date":"2026-10-01","day_kw":1260,"night_kw":305,"created_at":"2026-10-01 21:00:00"}
EOF
```

```bash
docker compose --env-file .env.local exec energosbyt_ch1 clickhouse-client --query "
SELECT reading_date, day_kw, night_kw, created_at
FROM energosbyt.fact_meter_readings FINAL
WHERE realty_id = 1 AND reading_date = '2026-10-01'
"
```

С `FINAL` остаётся одна актуальная строка: `day_kw = 1260`, `night_kw = 305`,
`created_at = 2026-10-01 21:00:00`.

## HTTP-сервис

```bash
curl http://localhost:8081/ping
curl 'http://localhost:8081/realty/1/readings?date_from=2026-10-01&date_to=2026-10-01'
curl 'http://localhost:8081/realty/1/payments?limit=10&offset=0'
```

`/ping` отвечает кодом 200. В readings возвращается одна актуальная строка за
дату с учётом корректировки. Payments возвращает платежи по убыванию
`created_at`, а `count` содержит их полное количество без пагинации.

## Отказ второй реплики

```bash
docker compose --env-file .env.local stop energosbyt_ch2
```

Пока вторая реплика остановлена, в топик отправляется ещё одно контрольное
сообщение:

```bash
docker compose --env-file .env.local exec -T energosbyt_kafka \
  kafka-console-producer --bootstrap-server localhost:9092 --topic gauges_shard1 <<'EOF'
{"realty_id":1,"user_id":1,"tariff_id":1,"gauge_id":1,"reading_date":"2026-10-02","day_kw":1270,"night_kw":310,"created_at":"2026-10-02 22:00:00"}
EOF

docker compose --env-file .env.local exec energosbyt_ch1 clickhouse-client --query "
SELECT count()
FROM energosbyt.fact_meter_readings
WHERE realty_id = 1 AND created_at = '2026-10-02 22:00:00'
"
```

Первая реплика возвращает `1`, то есть поток продолжает записываться. После
запуска второй реплики:

```bash
docker compose --env-file .env.local start energosbyt_ch2
docker compose --env-file .env.local exec energosbyt_ch2 clickhouse-client --query "
SELECT count()
FROM energosbyt.fact_meter_readings
WHERE realty_id = 1 AND created_at = '2026-10-02 22:00:00'
"
```

Вторая реплика также возвращает `1`: она догнала первую по журналу репликации.

## Платежи и собираемость

После полного прогона продюсера:

```bash
docker compose --env-file .env.local exec energosbyt_ch1 clickhouse-client --query "
SELECT
    (SELECT sum(price) FROM energosbyt.fact_payments_dist) AS paid,
    (SELECT sum(price) FROM energosbyt.fact_invoice_dist) AS charged,
    round(paid / charged * 100, 2) AS collection_percent
"
```

Сумма платежей больше нуля, но меньше суммы счетов. При контрольном прогоне
собираемость составила около 90%, поэтому на дашборде она также ниже 100%.

Наличие частичных платежей проверяется отдельно:

```bash
docker compose --env-file .env.local exec energosbyt_ch1 clickhouse-client --query "
SELECT realty_id, invoice_deadline, count() AS payments, sum(price) AS paid
FROM energosbyt.fact_payments_dist
GROUP BY realty_id, invoice_deadline
HAVING payments >= 2
ORDER BY payments DESC
LIMIT 5
"
```

Запрос возвращает счета с двумя платежами.

## Данные за весь период

```bash
docker compose --env-file .env.local exec energosbyt_ch1 clickhouse-client --query "
SELECT countDistinct(toYYYYMM(reading_date)) AS months
FROM energosbyt.fact_meter_readings_dist
"
```

После полного прогона результат равен `36`. Панели Grafana показывают данные со
всех трёх шардов за весь период с ноября 2023 года по октябрь 2026 года.

После проверки поток можно остановить:

```bash
make streamer-stop
```
