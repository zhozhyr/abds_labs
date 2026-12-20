from __future__ import annotations

import csv
import json
import os
import signal
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from types import FrameType
from typing import Any

from kafka import KafkaProducer  # type: ignore[import-untyped]

START = date(2023, 11, 1)
END = date(2026, 10, 31)
REALTY_COUNT = 1_000


def shard(realty_id: int) -> int:
    return (realty_id - 1) % 3 + 1


def send(producer: KafkaProducer, prefix: str, realty_id: int, value: dict[str, Any]) -> None:
    producer.send(f"{prefix}_shard{shard(realty_id)}", value=value)


def invoices_by_day() -> dict[date, list[list[str]]]:
    result: dict[date, list[list[str]]] = defaultdict(list)
    with Path("data/fact_invoice.csv").open(encoding="utf-8") as source:
        for row in csv.reader(source):
            result[date.fromisoformat(row[8][:10])].append(row)
    return result


def payment_rows(invoice: list[str]) -> list[dict[str, Any]]:
    realty_id = int(invoice[0])
    price = int(invoice[6])
    deadline = date.fromisoformat(invoice[7])
    kind = (realty_id + deadline.year + deadline.month) % 20
    if kind < 2:
        return []
    amounts: tuple[int, ...]
    if kind < 4:
        first_part = price // 2
        amounts = (first_part, price - first_part)
    elif kind == 4:
        amounts = (price + price // 20,)
    else:
        amounts = (price,)
    paid_at = deadline - timedelta(days=5)
    return [
        {
            "realty_id": realty_id,
            "user_id": int(invoice[1]),
            "price": amount,
            "invoice_deadline": deadline.isoformat(),
            "created_at": f"{paid_at + timedelta(days=index)} 12:00:00",
        }
        for index, amount in enumerate(amounts)
    ]


def main() -> None:
    stopping = False

    def stop(_signum: int, _frame: FrameType | None) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    producer = KafkaProducer(
        bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"),
        value_serializer=lambda value: json.dumps(value, separators=(",", ":")).encode(),
        batch_size=65_536,
        linger_ms=50,
        compression_type="gzip",
    )
    invoices = invoices_by_day()
    state_path = Path("data/streamer-state.json")
    completed = START - timedelta(days=1)
    if state_path.exists():
        completed = date.fromisoformat(json.loads(state_path.read_text())["date"])
    current = max(START, completed + timedelta(days=1))
    while current <= END and not stopping:
        elapsed = (current - START).days
        for realty_id in range(1, REALTY_COUNT + 1):
            send(
                producer,
                "gauges",
                realty_id,
                {
                    "realty_id": realty_id,
                    "user_id": realty_id,
                    "tariff_id": 1,
                    "gauge_id": realty_id
                    if realty_id > 50 or current < date(2025, 5, 1)
                    else 1000 + realty_id,
                    "reading_date": current.isoformat(),
                    "day_kw": 1000 + realty_id * 2 + elapsed * (3 + realty_id % 5),
                    "night_kw": 300 + realty_id + elapsed * (1 + realty_id % 3),
                    "created_at": f"{current.isoformat()} 08:00:00",
                },
            )
        for invoice in invoices.get(current, []):
            realty_id = int(invoice[0])
            for payment in payment_rows(invoice):
                send(producer, "payments", realty_id, payment)
        producer.flush()
        temporary = state_path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"date": current.isoformat()}))
        temporary.replace(state_path)
        current += timedelta(days=1)
    producer.close()


if __name__ == "__main__":
    main()
