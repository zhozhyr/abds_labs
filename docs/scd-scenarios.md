# Сценарии SCD

Перед выполнением запросов необходимо запустить проект и загрузить данные

```bash
make run
make setup
```

## SCD 1: смена ФИО

Изменить ФИО собственника

```bash
curl -X PATCH http://localhost:8080/users/1 \
  -H 'Content-Type: application/json' \
  -d '{"fio":"Петрова Анна Сергеевна"}'
```

Проверить текущее состояние справочника

```sql
SELECT id, fio
FROM energosbyt.dim_users FINAL
WHERE id = 1;
```

Запрос возвращает новое ФИО. Отдельная историческая версия ФИО в модели не хранится

## SCD 3: две смены телефона

Дважды изменить телефон

```bash
curl -X PATCH http://localhost:8080/users/1 \
  -H 'Content-Type: application/json' \
  -d '{"phone":"+79111111111"}'

curl -X PATCH http://localhost:8080/users/1 \
  -H 'Content-Type: application/json' \
  -d '{"phone":"+79222222222"}'
```

Проверить текущий и предыдущий телефоны

```sql
SELECT phone, phone_prev
FROM energosbyt.dim_users FINAL
WHERE id = 1;
```

phone содержит +79222222222, phone_prev = +79111111111

## SCD 2: изменение тарифа с 1 ноября

Посмотреть версии тарифа

```sql
SELECT id, price_day_kwph, price_night_kwph, valid_from, valid_to
FROM energosbyt.dim_tariffs FINAL
WHERE id = 1
ORDER BY valid_from;
```

Запрос возвращает два непересекающихся интервала. Граница между версиями 2025-11-01 00:00:00

Проверить версию до и после границы

```sql
SELECT id, price_day_kwph, price_night_kwph, valid_from, valid_to
FROM energosbyt.dim_tariffs FINAL
WHERE id = 1
  AND valid_from <= '2025-10-31 00:00:00'
  AND '2025-10-31 00:00:00' < valid_to;

SELECT id, price_day_kwph, price_night_kwph, valid_from, valid_to
FROM energosbyt.dim_tariffs FINAL
WHERE id = 1
  AND valid_from <= '2025-11-01 00:00:00'
  AND '2025-11-01 00:00:00' < valid_to;
```

Запросы возвращают разные версии тарифа

## SCD 2: пересчёт счёта за старый месяц

Сопоставить счёт с тарифом, который действовал на дату его выставления

```sql
SELECT
    i.created_at,
    i.price AS stored_price,
    i.day_kw * t.price_day_kwph + i.night_kw * t.price_night_kwph AS calculated_price,
    t.valid_from,
    t.valid_to
FROM energosbyt.fact_invoice AS i
INNER JOIN
(
    SELECT *
    FROM energosbyt.dim_tariffs FINAL
) AS t
    ON i.tariff_id = t.id
    AND t.valid_from <= i.created_at
    AND i.created_at < t.valid_to
WHERE i.realty_id = 1
ORDER BY i.created_at;
```

stored_price совпадает с calculated_price. Старые счета используют старую версию тарифа и не меняются после появления новой версии.

## Корректировка показания

Дважды передать показание за одну дату

```bash
curl -X POST http://localhost:8080/realty/1/readings \
  -H 'Content-Type: application/json' \
  -d '{"user_id":1,"gauge_id":1001,"tariff_id":1,"reading_date":"2026-10-01","day_kw":6000,"night_kw":3000}'

curl -X POST http://localhost:8080/realty/1/readings \
  -H 'Content-Type: application/json' \
  -d '{"user_id":1,"gauge_id":1001,"tariff_id":1,"reading_date":"2026-10-01","day_kw":6001,"night_kw":3001}'
```

Без FINAL видны исходное показание и корректировки

```sql
SELECT reading_date, day_kw, night_kw, created_at
FROM energosbyt.fact_meter_readings
WHERE realty_id = 1
  AND reading_date = '2026-10-01'
ORDER BY created_at;
```

С FINAL остаётся только последняя версия

```sql
SELECT reading_date, day_kw, night_kw, created_at
FROM energosbyt.fact_meter_readings FINAL
WHERE realty_id = 1
  AND reading_date = '2026-10-01';
```

## Замена счётчика

Установить новый счётчик

```bash
curl -X POST http://localhost:8080/realty/1/gauges \
  -H 'Content-Type: application/json' \
  -d '{"gauge_id":51}'
```

Посмотреть события установки и аннулирования

```sql
SELECT gauge_id, realty_id, created_at, sign, version
FROM energosbyt.fact_gauge_bindings
WHERE realty_id = 1
ORDER BY version, sign;
```

Для старой установки присутствует пара sign = 1 и sign = -1 с одинаковой версией
Новая установка имеет увеличенную версию

Проверить активную установку после схлопывания
```sql
SELECT gauge_id, realty_id, created_at, sign, version
FROM energosbyt.fact_gauge_bindings FINAL
WHERE realty_id = 1;
```

Запрос возвращает новый активный счётчик

## Удаление ошибочной строки

Добавить строку с лишним нулём

```sql
INSERT INTO energosbyt.fact_invoice VALUES
    (1, 1, 1, 1, 999999, 0, 999999999, '2026-11-10', '2026-10-31 10:00:00');
```

Удалить её

```sql
ALTER TABLE energosbyt.fact_invoice DELETE
WHERE realty_id = 1
  AND day_kw = 999999
  AND price = 999999999
SETTINGS mutations_sync = 1;
```

Проверить результат

```sql
SELECT count()
FROM energosbyt.fact_invoice
WHERE realty_id = 1
  AND day_kw = 999999
  AND price = 999999999;
```

Запрос возвращает 0
