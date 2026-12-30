#!/usr/bin/env bash
set -euo pipefail

# shellcheck disable=SC1091
source scripts/common.sh

for topic in gauges_shard1 gauges_shard2 gauges_shard3 payments_shard1 payments_shard2 payments_shard3; do
  "${compose[@]}" exec -T energosbyt_kafka kafka-topics --bootstrap-server "localhost:${KAFKA_INTERNAL_PORT}" \
    --create --if-not-exists --partitions 1 --replication-factor 1 --topic "$topic"
done

for shard in 1 2 3; do
  node=$((shard * 2 - 1))
  "${compose[@]}" exec -T "energosbyt_ch${node}" clickhouse-client \
    --port "$CLICKHOUSE_INTERNAL_PORT" --user "$CLICKHOUSE_USER" --password "$CLICKHOUSE_PASSWORD" \
    --param_broker "${KAFKA_INTERNAL_HOST}:${KAFKA_INTERNAL_PORT}" --multiquery \
    < "sql/kafka-shard${shard}.sql"
done
