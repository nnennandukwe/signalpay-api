from __future__ import annotations

from copy import deepcopy
from typing import Annotated, Any

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from signalpay_contracts import build_payment_event, verify_session


class Payment(BaseModel):
    payment_id: str = Field(alias="paymentId")
    customer_id: str = Field(alias="customerId")
    amount: int
    currency: str
    status: str

    model_config = {"populate_by_name": True}


INITIAL_PAYMENTS: dict[str, dict[str, Any]] = {
    "pay_1001": {
        "paymentId": "pay_1001",
        "customerId": "cus_9001",
        "amount": 12500,
        "currency": "USD",
        "status": "authorized",
    },
    "pay_1002": {
        "paymentId": "pay_1002",
        "customerId": "cus_9002",
        "amount": 4900,
        "currency": "USD",
        "status": "pending",
    },
}

payments: dict[str, dict[str, Any]] = deepcopy(INITIAL_PAYMENTS)
payment_events: list[dict[str, Any]] = []
idempotency_results: dict[tuple[str, str], dict[str, Any]] = {}

app = FastAPI(
    title="SignalPay Payments API",
    summary="Payment authorization and capture API for SignalPay operations.",
)


def reset_state() -> None:
    payments.clear()
    payments.update(deepcopy(INITIAL_PAYMENTS))
    payment_events.clear()
    idempotency_results.clear()


def require_principal(
    authorization: str | None,
    *,
    required_scope: str | None = None,
) -> None:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Bearer session token is required")

    token = authorization.removeprefix("Bearer ").strip()
    try:
        principal = verify_session(token, "payments-api")
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    if required_scope and required_scope not in principal.scopes:
        raise HTTPException(
            status_code=403,
            detail=f"{required_scope} scope is required",
        )


def build_review_event(payment: dict[str, Any]) -> dict[str, Any]:
    """Build the payment event emitted when operator review is required.

    Note: The shared signalpay-contracts schema currently enumerates only
    pending/authorized/captured/failed payment statuses.
    """
    return dict(
        build_payment_event(
            payment_id=payment["paymentId"],
            customer_id=payment["customerId"],
            amount=payment["amount"],
            currency=payment["currency"],
            status="pending",
        )
    )


@app.get("/payments/{payment_id}", response_model=Payment, response_model_by_alias=True)
def get_payment(
    payment_id: str,
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> dict[str, Any]:
    require_principal(authorization)
    if payment_id not in payments:
        raise HTTPException(status_code=404, detail="payment not found")
    return payments[payment_id]


@app.post("/payments/{payment_id}/capture", response_model=Payment, response_model_by_alias=True)
def capture_payment(
    payment_id: str,
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
    idempotency_key: Annotated[
        str | None,
        Header(alias="Idempotency-Key"),
    ] = None,
) -> dict[str, Any]:
    require_principal(authorization, required_scope="payments:capture")
    if not idempotency_key:
        raise HTTPException(status_code=400, detail="Idempotency-Key header is required")
    if payment_id not in payments:
        raise HTTPException(status_code=404, detail="payment not found")

    result_key = (payment_id, idempotency_key)
    if result_key in idempotency_results:
        return idempotency_results[result_key]

    payment = payments[payment_id]
    payment["status"] = "captured"

    event = build_payment_event(
        payment_id=payment["paymentId"],
        customer_id=payment["customerId"],
        amount=payment["amount"],
        currency=payment["currency"],
        status="captured",
    )
    payment_events.append(dict(event))
    idempotency_results[result_key] = deepcopy(payment)
    return payment


@app.post("/payments/{payment_id}/review", response_model=Payment, response_model_by_alias=True)
def review_payment(
    payment_id: str,
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
    idempotency_key: Annotated[
        str | None,
        Header(alias="Idempotency-Key"),
    ] = None,
) -> dict[str, Any]:
    """Mark a payment for operator review and emit the review event."""
    require_principal(authorization, required_scope="payments:capture")
    if not idempotency_key:
        raise HTTPException(status_code=400, detail="Idempotency-Key header is required")
    if payment_id not in payments:
        raise HTTPException(status_code=404, detail="payment not found")

    result_key = (f"review:{payment_id}", idempotency_key)
    if result_key in idempotency_results:
        return idempotency_results[result_key]

    payment = payments[payment_id]
    payment["status"] = "pending"

    payment_events.append(build_review_event(payment))
    idempotency_results[result_key] = deepcopy(payment)
    return payment
