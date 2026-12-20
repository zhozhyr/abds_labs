from datetime import date, datetime

from pydantic import BaseModel, field_serializer


class Payment(BaseModel):
    price: int
    invoice_deadline: date
    created_at: datetime

    @field_serializer("created_at")
    def serialize_datetime(self, value: datetime) -> str:
        return value.strftime("%Y-%m-%d %H:%M:%S")


class Payments(BaseModel):
    payments: list[Payment]
    count: int
