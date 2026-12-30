#!/usr/bin/env bash
set -euo pipefail

# shellcheck disable=SC1091
source scripts/common.sh

if [[ ! -d data ]]; then
  echo "data/ is missing; run 'make gen' first" >&2
  exit 1
fi

tables=(dim_realty dim_gauges dim_tariffs dim_users fact_gauge_bindings fact_invoice)
for table in "${tables[@]}"; do
  "${client[@]}" --alter_sync 2 \
    --query "TRUNCATE TABLE ${CLICKHOUSE_DATABASE}.${table} ON CLUSTER energosbyt"
done
# Reload identical CSV blocks as well as new ones.
for table in "${tables[@]}"; do
  echo "Loading ${table}..."
  "${client[@]}" --insert_distributed_sync 1 --insert_quorum 2 --insert_deduplicate 0 \
    --query "INSERT INTO ${CLICKHOUSE_DATABASE}.${table}_dist FORMAT CSV" < "data/${table}.csv"
done
