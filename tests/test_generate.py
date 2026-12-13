from datetime import date

from scripts.generate import END_DATE, START_DATE, days, months
from scripts.stream import payment_rows


def test_period_contains_1096_days() -> None:
    generated = list(days())
    assert len(generated) == 1096
    assert generated[0] == START_DATE
    assert generated[-1] == END_DATE


def test_period_contains_36_months() -> None:
    generated = list(months())
    assert len(generated) == 36
    assert generated[0] == date(2023, 11, 1)
    assert generated[-1] == date(2026, 10, 1)


def invoice(realty_id: int) -> list[str]:
    return [
        str(realty_id),
        str(realty_id),
        "1",
        "1",
        "100",
        "50",
        "10000",
        "2023-12-10",
        "2023-11-30 10:00:00",
    ]


def test_payments_include_unpaid_split_and_overpaid_invoices() -> None:
    assert payment_rows(invoice(5)) == []
    assert [row["price"] for row in payment_rows(invoice(7))] == [5000, 5000]
    assert [row["price"] for row in payment_rows(invoice(9))] == [10500]
    assert [row["price"] for row in payment_rows(invoice(10))] == [10000]
