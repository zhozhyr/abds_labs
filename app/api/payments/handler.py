from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse

from app.api.common import error, parse_non_negative
from app.api.payments.schema import Payment, Payments
from app.database import Repository, create_repository

router = APIRouter(prefix="/realty", tags=["payments"])


@router.get("/{realty_id}/payments", response_model=Payments)
def get_payments(
    realty_id: int,
    repository: Annotated[Repository, Depends(create_repository)],
    limit: Annotated[str, Query()] = "10",
    offset: Annotated[str, Query()] = "0",
) -> Payments | JSONResponse:
    try:
        parsed_limit = parse_non_negative(limit, "limit")
        parsed_offset = parse_non_negative(offset, "offset")
    except ValueError as exc:
        return error(f'invalid "{exc.args[0]}" parameter', status.HTTP_400_BAD_REQUEST)
    if not repository.exists("dim_realty", realty_id):
        return error("Not found", status.HTTP_404_NOT_FOUND)
    rows, count = repository.get_payments(realty_id, parsed_limit, parsed_offset)
    payments = [
        Payment.model_validate(dict(zip(Payment.model_fields, row, strict=True))) for row in rows
    ]
    return Payments(payments=payments, count=count)
