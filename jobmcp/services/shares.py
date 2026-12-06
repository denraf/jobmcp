"""Emailing a job to someone else. Only a count per user is kept (to enforce
the daily limit); the recipient's address and name are used once, then
dropped."""

from __future__ import annotations

import re
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import config, emails
from ..mailer import Mail
from ..orm import Job, JobShare, User, utcnow
from . import ServiceError

WINDOW = timedelta(hours=24)
NAME_MAX = 80
_BAD = r"\s<>,;:\"()\[\]\\@"
EMAIL = re.compile(rf"^[^{_BAD}]+@[^{_BAD}]+\.[^{_BAD}]+$")


def _line(text: str) -> str:
    """One printable line: control characters (newlines too) become spaces, so
    nothing typed here can add a header or a paragraph to the email."""
    return " ".join(
        "".join(c if c.isprintable() else " " for c in text).split()
    )


def _name(value: str, what: str) -> str:
    v = _line(value or "")
    if not v:
        raise ServiceError(f"enter {what}")
    if len(v) > NAME_MAX:
        raise ServiceError(f"{what} is too long (at most {NAME_MAX} letters)")
    return v


def _used(s: Session, user_id: int) -> int:
    return s.scalar(
        select(func.count(JobShare.id)).where(
            JobShare.user_id == user_id,
            JobShare.created_at > utcnow() - WINDOW,
        )
    )


def remaining(s: Session, user_id: int) -> int:
    return max(0, config.SHARES_PER_DAY - _used(s, user_id))


def share(
    s: Session,
    user: User,
    job_id: int,
    your_name: str,
    to_name: str,
    to_email: str,
) -> tuple[Mail, int]:
    """-> (the email to send once committed, shares left today)."""
    if config.REQUIRE_EMAIL_VERIFICATION and not user.email_verified_at:
        raise ServiceError("confirm your email address before sharing", 403)
    your_name = _name(your_name, "your name")
    to_name = _name(to_name, "their name")
    to_email = (to_email or "").strip().lower()
    if len(to_email) > 255 or not EMAIL.match(to_email):
        raise ServiceError("enter a valid email address for them")
    job = s.get(Job, job_id)
    if not job or not job.active:
        raise ServiceError("this job is no longer open", 404)
    # serialise a user's own shares so two tabs can't both take the last one
    s.scalar(select(User.id).where(User.id == user.id).with_for_update())
    if _used(s, user.id) >= config.SHARES_PER_DAY:
        raise ServiceError(
            f"you can share {config.SHARES_PER_DAY} jobs a day; "
            "try again tomorrow",
            429,
        )
    s.add(JobShare(user_id=user.id))
    s.flush()
    mail = emails.shared_job(
        to_email,
        to_name,
        your_name,
        _line(job.title),
        _line(job.company or ""),
        job.id,
    )
    return mail, remaining(s, user.id)
