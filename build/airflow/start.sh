#!/usr/bin/env bash
set -euo pipefail

python /opt/airflow/configure.py
airflow db migrate
airflow connections import --overwrite /opt/airflow/connections.json

airflow api-server &
airflow scheduler &
airflow dag-processor &
wait -n
