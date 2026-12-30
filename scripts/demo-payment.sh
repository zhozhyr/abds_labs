#!/usr/bin/env bash
set -euo pipefail

# shellcheck disable=SC1091
source scripts/common.sh

realty_id=999999
deadline=2023-12-10
created_at="2023-12-08 12:00:00"
payment="realty_id = $realty_id AND user_id = $realty_id AND price = 10000
  AND invoice_deadline = '$deadline' AND created_at = '$created_at'"

case "$1" in
  orphan)
    "${client[@]}" --query "
      INSERT INTO energosbyt.fact_payments_dist
      SETTINGS insert_distributed_sync = 1, insert_quorum = 2
      SELECT $realty_id, $realty_id, 10000, toDate('$deadline'), toDateTime('$created_at')
      WHERE NOT EXISTS (SELECT 1 FROM energosbyt.fact_payments_dist WHERE $payment)
    "
    ;;
  fix)
    for table in fact_payments bad_payments; do
      "${client[@]}" --mutations_sync 2 --query "
        ALTER TABLE energosbyt.$table ON CLUSTER energosbyt DELETE WHERE $payment
      "
    done
    ;;
esac
