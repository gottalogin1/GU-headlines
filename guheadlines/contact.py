"""The contact form (/contact): how readers reach the person who runs the
site without an email address on the site (the owner's rule).

A message is kept in the database (contact_messages) and read by the owner
on /admin/messages, behind STATS_PASSWORD, so the form is on only while
STATS_PASSWORD is set. With DISCORD_WEBHOOK_URL, the owner also gets a short
note in Discord: the topic only, never the message or the sender's address.
Messages are deleted KEEP_DAYS after they were sent (the worker, each hour),
as the privacy policy says.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select, update

from .db import session_scope
from .models import ContactMessage
from .settings import Settings

log = logging.getLogger(__name__)

# What a message can be about, in the order the form lists them.
TOPICS = {
    "question": "A question or an idea",
    "correction": "A wrong or broken listing",
    "privacy": "My personal information (see, change or delete it)",
    "copyright": "A copyright complaint",
    "purchase": "Something I paid for, or a refund",
    "outlet": "I publish one of the news sources",
    "accessibility": "Something hard to use",
}
DEFAULT_TOPIC = "question"

MAX_NAME = 100
MAX_EMAIL = 254
MIN_MESSAGE = 10
MAX_MESSAGE = 4000
# How long a message is kept.
KEEP_DAYS = 365
# Messages on one page of /admin/messages.
PAGE_SIZE = 50


def is_on(settings: Settings) -> bool:
    """The owner reads the messages on a private page, which needs STATS_PASSWORD."""
    return bool(settings.stats_password)


@dataclass(frozen=True)
class Inbox:
    messages: list[ContactMessage]
    total: int
    waiting: int


def save(topic: str, name: str, email: str, message: str) -> int:
    """Keep a checked message. Returns its number."""
    with session_scope() as session:
        row = ContactMessage(
            topic=topic if topic in TOPICS else DEFAULT_TOPIC,
            name=name or None,
            email=email or None,
            message=message,
        )
        session.add(row)
        session.flush()
        return row.id


def inbox(page: int = 1) -> Inbox:
    """The newest messages first, and how many wait for an answer."""
    with session_scope() as session:
        rows = session.scalars(
            select(ContactMessage)
            .order_by(ContactMessage.created_at.desc(), ContactMessage.id.desc())
            .offset((page - 1) * PAGE_SIZE)
            .limit(PAGE_SIZE)
        ).all()
        total = session.scalar(select(func.count(ContactMessage.id))) or 0
        session.expunge_all()
    return Inbox(list(rows), total, waiting())


def waiting() -> int:
    """How many messages are not marked answered."""
    with session_scope() as session:
        return (
            session.scalar(
                select(func.count(ContactMessage.id)).where(ContactMessage.answered_at.is_(None))
            )
            or 0
        )


def mark(message_id: int, answered: bool, now: datetime | None = None) -> bool:
    """Mark a message answered (or not). False when there is no such message."""
    now = now or datetime.now(timezone.utc)
    with session_scope() as session:
        done = session.execute(
            update(ContactMessage)
            .where(ContactMessage.id == message_id)
            .values(answered_at=now if answered else None)
        ).rowcount
    return bool(done)


def remove(message_id: int) -> bool:
    with session_scope() as session:
        done = session.execute(
            delete(ContactMessage).where(ContactMessage.id == message_id)
        ).rowcount
    return bool(done)


def delete_old(now: datetime | None = None) -> int:
    """Delete the messages sent more than KEEP_DAYS ago. Returns how many."""
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=KEEP_DAYS)
    with session_scope() as session:
        gone = session.execute(
            delete(ContactMessage).where(ContactMessage.created_at < cutoff)
        ).rowcount
    if gone:
        log.info("contact form: %d messages older than %d days deleted", gone, KEEP_DAYS)
    return gone
