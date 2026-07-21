"""Order Service business logic.

The one service that makes real outbound calls to its siblings — this is
what makes cross-service incidents genuine rather than scripted (Phase 1,
Section 2): creating an order actually calls user-service to validate the
user exists, and actually calls notification-service to send a
confirmation. If either of those is slow, faulted, or down (via
`/__chaos/inject` on that service), order creation is affected for real.
"""

import uuid
from datetime import UTC, datetime
from enum import StrEnum

import httpx
from fastapi import APIRouter
from pydantic import BaseModel, Field

from .config import Settings, get_settings
from .errors import NotFoundError, UpstreamServiceError
from .logging_config import get_logger

log = get_logger(__name__)

# Kept short and specific to this service's own timeout tolerance — a
# chaos-injected `timeout` fault (default 30s, see chaos.py) on
# user-service will make this trip, producing a genuine 502 rather than
# hanging the caller indefinitely.
_UPSTREAM_TIMEOUT_SECONDS = 5.0


class OrderStatus(StrEnum):
    CREATED = "created"
    CONFIRMED = "confirmed"


class OrderItem(BaseModel):
    product_id: str
    quantity: int = Field(ge=1)


class CreateOrderRequest(BaseModel):
    user_id: str
    items: list[OrderItem] = Field(min_length=1)


class Order(BaseModel):
    order_id: str
    user_id: str
    items: list[OrderItem]
    status: OrderStatus
    created_at: datetime


_ORDERS: dict[str, Order] = {}

router = APIRouter(tags=["orders"])


async def _verify_user_exists(user_id: str, settings: Settings) -> None:
    """Calls user-service to confirm `user_id` is real before creating an
    order for them. Any failure here — 404, timeout, connection error —
    is translated into this service's own error types, never a raw
    httpx exception leaking out.
    """
    url = f"{settings.user_service_url}/users/{user_id}"
    try:
        async with httpx.AsyncClient(timeout=_UPSTREAM_TIMEOUT_SECONDS) as client:
            response = await client.get(url)
    except httpx.RequestError as exc:
        log.warning("user_service_unreachable", user_id=user_id, error=str(exc))
        raise UpstreamServiceError("Could not reach user-service to validate the user.") from exc

    if response.status_code == 404:
        raise NotFoundError(f"User {user_id} not found.")
    if response.status_code >= 500:
        log.warning("user_service_error", user_id=user_id, status_code=response.status_code)
        raise UpstreamServiceError("user-service returned an error while validating the user.")


async def _send_order_confirmation(order: Order, settings: Settings) -> None:
    """Best-effort: a notification failure should not fail order
    creation — the order is real regardless of whether the confirmation
    email goes out. Failures are logged, not raised, which is itself a
    deliberate design choice worth being able to point at in an incident
    investigation ("why didn't the customer get an email" vs. "why did
    order creation fail" are different questions).
    """
    url = f"{settings.notification_service_url}/notifications/email"
    payload = {
        "to": f"{order.user_id}@example.com",
        "subject": "Order confirmation",
        "body": f"Your order {order.order_id} has been created.",
    }
    try:
        async with httpx.AsyncClient(timeout=_UPSTREAM_TIMEOUT_SECONDS) as client:
            await client.post(url, json=payload)
    except httpx.RequestError as exc:
        log.warning("notification_service_unreachable", order_id=order.order_id, error=str(exc))


@router.post("/orders", response_model=Order, status_code=201)
async def create_order(data: CreateOrderRequest) -> Order:
    settings = get_settings()
    await _verify_user_exists(data.user_id, settings)

    order = Order(
        order_id=f"ord_{uuid.uuid4().hex[:12]}",
        user_id=data.user_id,
        items=data.items,
        status=OrderStatus.CREATED,
        created_at=datetime.now(UTC),
    )
    _ORDERS[order.order_id] = order

    await _send_order_confirmation(order, settings)

    return order


@router.get("/orders/{order_id}", response_model=Order)
async def get_order(order_id: str) -> Order:
    order = _ORDERS.get(order_id)
    if order is None:
        raise NotFoundError(f"Order {order_id} not found.")
    return order


@router.get("/users/{user_id}/orders", response_model=list[Order])
async def get_order_history(user_id: str) -> list[Order]:
    return [order for order in _ORDERS.values() if order.user_id == user_id]
