#!/usr/bin/env bash
set -euo pipefail

# shellcheck disable=SC1091
source scripts/common.sh

"${client[@]}" --multiquery < sql/drop.sql

groups=(
  clickhouse_gauges_shard1 clickhouse_gauges_shard2 clickhouse_gauges_shard3
  clickhouse_payments_shard1 clickhouse_payments_shard2 clickhouse_payments_shard3
)
topics=(
  gauges_shard1 gauges_shard2 gauges_shard3
  payments_shard1 payments_shard2 payments_shard3
)

for group in "${groups[@]}"; do
  "${compose[@]}" exec -T energosbyt_kafka kafka-consumer-groups \
    --bootstrap-server "localhost:${KAFKA_INTERNAL_PORT}" --delete --group "$group" >/dev/null 2>&1 || true
done
for topic in "${topics[@]}"; do
  "${compose[@]}" exec -T energosbyt_kafka kafka-topics \
    --bootstrap-server "localhost:${KAFKA_INTERNAL_PORT}" --delete --topic "$topic" >/dev/null 2>&1 || true
done

# DROP удаляет пути реплик асинхронно, поэтому сначала ждём завершения очистки.
for _ in {1..15}; do
  remaining=$("${client[@]}" --query "
    SELECT
      (SELECT count() FROM system.zookeeper WHERE path = '/clickhouse/tables/1') +
      (SELECT count() FROM system.zookeeper WHERE path = '/clickhouse/tables/2') +
      (SELECT count() FROM system.zookeeper WHERE path = '/clickhouse/tables/3')
  " 2>/dev/null || echo 1)
  [[ "$remaining" == "0" ]] && break
  sleep 2
done

# Остатки дерева убираются последними, чтобы новая схема не пересеклась со
# старой фоновой очисткой.
printf 'rmr /clickhouse/tables 100000\ny\n' \
  | "${compose[@]}" exec -T energosbyt_keeper1 \
    clickhouse-keeper-client --host localhost --port 9181 >/dev/null 2>&1 || true

# Удаляем выполненные задания ON CLUSTER, но сохраняем корень очереди: на него
# подписаны DDL workers работающих узлов.
while IFS= read -r task; do
  [[ -z "$task" ]] && continue
  printf 'rmr /clickhouse/task_queue/ddl/%s 100000\ny\n' "$task" \
    | "${compose[@]}" exec -T energosbyt_keeper1 \
      clickhouse-keeper-client --host localhost --port 9181 >/dev/null 2>&1 || true
done < <("${client[@]}" --format TSVRaw --query \
  "SELECT name FROM system.zookeeper WHERE path = '/clickhouse/task_queue/ddl'" 2>/dev/null || true)
