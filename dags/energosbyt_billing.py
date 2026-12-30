from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import clickhouse_connect
from airflow.exceptions import AirflowException
from airflow.sdk import dag, get_current_context, task
from airflow.sdk.bases.hook import BaseHook

TIMEZONE = ZoneInfo("Europe/Moscow")

INVOICE_MONTH = "toStartOfMonth(subtractMonths(deadline, 1)) = {month:Date}"
PAYMENT_MONTH = "toStartOfMonth(subtractMonths(invoice_deadline, 1)) = {month:Date}"
ORPHAN_PAYMENTS = f"""
    FROM energosbyt.fact_payments_dist
    WHERE {PAYMENT_MONTH}
      AND (realty_id, invoice_deadline) GLOBAL NOT IN (
          SELECT realty_id, deadline FROM energosbyt.fact_invoice_dist WHERE {INVOICE_MONTH}
      )
"""

INSERT_SETTINGS = {"insert_distributed_sync": 1, "insert_quorum": 2}


def ch_client():
    conn = BaseHook.get_connection("energosbyt_ch")
    return clickhouse_connect.get_client(
        host=conn.host,
        port=conn.port,
        username=conn.login,
        password=conn.password or "",
        database=conn.schema,
    )


def drop_partition(client, table: str, month: date) -> None:
    client.command(
        f"ALTER TABLE energosbyt.{table} ON CLUSTER energosbyt DROP PARTITION {month:%Y%m}",
        settings={"alter_sync": 2},
    )


@dag(
    dag_id="energosbyt_billing",
    schedule="0 3 11 * *",
    start_date=datetime(2023, 11, 1, tzinfo=TIMEZONE),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(seconds=15)},
)
def energosbyt_billing():
    @task
    def refresh_billing_month() -> str:
        start = get_current_context()["data_interval_start"]
        if start is None:
            raise AirflowException("Контекст прогона не содержит data_interval_start")
        month = start.astimezone(TIMEZONE).date().replace(day=1)

        with ch_client() as client:
            drop_partition(client, "mart_billing", month)
            client.command(
                f"""
                INSERT INTO energosbyt.mart_billing_dist
                    (billing_month, realty_id, address, charged, paid, debt)
                SELECT {{month:Date}}, i.realty_id, any(r.address),
                       sum(i.charged), sum(p.paid),
                       toInt64(sum(i.charged)) - toInt64(sum(p.paid))
                FROM (
                    SELECT realty_id, deadline, sum(price) AS charged
                    FROM energosbyt.fact_invoice_dist
                    WHERE {INVOICE_MONTH}
                    GROUP BY realty_id, deadline
                ) AS i
                GLOBAL LEFT JOIN (
                    SELECT realty_id, invoice_deadline, sum(price) AS paid
                    FROM energosbyt.fact_payments_dist
                    WHERE {PAYMENT_MONTH}
                    GROUP BY realty_id, invoice_deadline
                ) AS p ON i.realty_id = p.realty_id AND i.deadline = p.invoice_deadline
                GLOBAL LEFT ANY JOIN energosbyt.dim_realty_dist AS r ON i.realty_id = r.id
                GROUP BY i.realty_id
                """,
                parameters={"month": month},
                settings=INSERT_SETTINGS,
            )
        return month.isoformat()

    @task
    def validate_billing(month: str) -> dict:
        params = {"month": date.fromisoformat(month)}
        with ch_client() as client:
            invoice_rows, invoice_charged = client.query(
                f"""
                SELECT count(), sum(price)
                FROM energosbyt.fact_invoice_dist WHERE {INVOICE_MONTH}
                """,
                parameters=params,
            ).first_row
            mart_rows, charged, paid = client.query(
                """
                SELECT count(), sum(charged), sum(paid)
                FROM energosbyt.mart_billing_dist WHERE billing_month = {month:Date}
                """,
                parameters=params,
            ).first_row
            if (mart_rows, charged) != (invoice_rows, invoice_charged):
                raise AirflowException(
                    f"{month}: витрина {mart_rows} строк, начислено {charged}; "
                    f"счетов {invoice_rows}, сумма счетов {invoice_charged}"
                )
            orphans = client.query(
                f"SELECT count() AS orphans {ORPHAN_PAYMENTS}", parameters=params
            ).first_item["orphans"]
        return {"month": month, "charged": charged, "paid": paid, "orphans": orphans}

    @task.branch
    def pick_path(report: dict) -> str:
        return "quarantine" if report["orphans"] else "publish"

    @task
    def quarantine(report: dict) -> dict:
        month = date.fromisoformat(report["month"])
        with ch_client() as client:
            drop_partition(client, "bad_payments", month)
            client.command(
                f"""
                INSERT INTO energosbyt.bad_payments_dist
                SELECT realty_id, user_id, price, invoice_deadline, created_at, now()
                {ORPHAN_PAYMENTS}
                """,
                parameters={"month": month},
                settings=INSERT_SETTINGS,
            )
        return report

    @task
    def publish(report: dict) -> dict:
        print(f"Витрина месяца {report['month']} опубликована")
        return report

    @task(trigger_rule="none_failed_min_one_success")
    def summary() -> None:
        ti = get_current_context()["ti"]
        report = ti.xcom_pull(task_ids="publish") or ti.xcom_pull(task_ids="quarantine")
        print(
            f"Месяц: {report['month']}, начислено: {report['charged']}, "
            f"собрано: {report['paid']}, сирот: {report['orphans']}"
        )

    report = validate_billing(refresh_billing_month())
    branch = pick_path(report)
    quarantined = quarantine(report)
    published = publish(report)
    branch >> [quarantined, published] >> summary()


energosbyt_billing()
