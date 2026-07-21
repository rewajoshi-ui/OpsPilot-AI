"""Notification Service business logic.

Fake providers only, as scoped — no real email/SMS API is called. What's
real is the async queue + background worker: `POST /notifications/email`
enqueues and returns immediately with status "queued"; a background task
consumes the queue and "delivers" (writes to an in-memory delivery log)
a little while later. This two-step shape is what makes a queue-backlog
chaos scenario meaningful — pausing the worker (see `pause_worker`
below, wired to a chaos fault type in a later milestone if needed) would
make notifications pile up in "queued" instead of reaching "sent".
"""

import asyncio
import random
import uuid
from datetime import UTC, datetime
from enum import StrEnum

from fastapi import APIRouter
from pydantic import BaseModel

from .errors import NotFoundError
from .logging_config import get_logger

log = get_logger(__name__)


class Channel(StrEnum):
    EMAIL = "email"
    SMS = "sms"


class DeliveryStatus(StrEnum):
    QUEUED = "queued"
    SENT = "sent"
    FAILED = "failed"


class SendEmailRequest(BaseModel):
    to: str
    subject: str
    body: str


class SendSmsRequest(BaseModel):
    to: str
    body: str


class Notification(BaseModel):
    notification_id: str
    channel: Channel
    to: str
    status: DeliveryStatus
    created_at: datetime
    delivered_at: datetime | None = None


_NOTIFICATIONS: dict[str, Notification] = {}
_QUEUE: asyncio.Queue[str] = asyncio.Queue()

# A worker "pause" flag — separate from the generic chaos fault types
# (latency/http_500/timeout/random_failure), because a queue backlog is
# a fundamentally different failure shape: requests keep succeeding
# (202 queued) while nothing actually gets delivered. Toggled by the
# same in-memory pattern as chaos.py's active fault, kept local to this
# service since it's specific to notification-service's own queue.
_worker_paused = False


def pause_worker() -> None:
    global _worker_paused
    _worker_paused = True


def resume_worker() -> None:
    global _worker_paused
    _worker_paused = False


async def _deliver(notification_id: str) -> None:
    """Simulates provider latency and a small, realistic failure rate —
    this is what "fake provider" means here: no network call, but not
    instant or 100% successful either.
    """
    await asyncio.sleep(random.uniform(0.05, 0.3))

    notification = _NOTIFICATIONS[notification_id]
    if random.random() < 0.05:
        notification.status = DeliveryStatus.FAILED
        log.warning("notification_delivery_failed", notification_id=notification_id)
    else:
        notification.status = DeliveryStatus.SENT
        notification.delivered_at = datetime.now(UTC)
        log.info(
            "notification_delivered", notification_id=notification_id, channel=notification.channel
        )


async def worker_loop() -> None:
    """Background task, started in main.py's lifespan. Consumes
    `_QUEUE` one notification id at a time — while `_worker_paused` is
    set, it simply doesn't pull from the queue, so notifications
    accumulate in "queued" exactly like a real backed-up worker.
    """
    while True:
        if _worker_paused:
            await asyncio.sleep(0.5)
            continue
        notification_id = await _QUEUE.get()
        try:
            await _deliver(notification_id)
        finally:
            _QUEUE.task_done()


router = APIRouter(prefix="/notifications", tags=["notifications"])


def _enqueue(channel: Channel, to: str) -> Notification:
    notification = Notification(
        notification_id=f"ntf_{uuid.uuid4().hex[:12]}",
        channel=channel,
        to=to,
        status=DeliveryStatus.QUEUED,
        created_at=datetime.now(UTC),
    )
    _NOTIFICATIONS[notification.notification_id] = notification
    _QUEUE.put_nowait(notification.notification_id)
    return notification


@router.post("/email", response_model=Notification, status_code=202)
async def send_email(data: SendEmailRequest) -> Notification:
    log.info("email_queued", to=data.to, subject=data.subject)
    return _enqueue(Channel.EMAIL, data.to)


@router.post("/sms", response_model=Notification, status_code=202)
async def send_sms(data: SendSmsRequest) -> Notification:
    log.info("sms_queued", to=data.to)
    return _enqueue(Channel.SMS, data.to)


@router.get("/{notification_id}", response_model=Notification)
async def get_notification(notification_id: str) -> Notification:
    notification = _NOTIFICATIONS.get(notification_id)
    if notification is None:
        raise NotFoundError(f"Notification {notification_id} not found.")
    return notification
