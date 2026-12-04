"""Scheduled sync: claim due boards, fetch via the vendor parser, upsert jobs.

Network I/O happens outside any DB transaction, and each board is claimed with
an atomic UPDATE (a lease), so several workers can run side by side without
syncing the same board twice.
"""

from __future__ import annotations

import logging
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Callable

import requests
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import defer

from .. import classify, config, db, salary
from ..models import Job as Fetched
from ..models import fit, strip_data_uris
from ..orm import Board, Job, SyncRun, utcnow
from ..vendors import VENDORS
from ..vendors.base import BoardGone
from . import ServiceError, tasks

log = logging.getLogger("jobmcp.sync")
LEASE_MIN = 10

Fetcher = Callable[[str, str], list[Fetched]]


def previous_jobs(vendor: str, board: str) -> dict[str, Fetched]:
    """What is already stored for a board, by posting URL. Vendors whose list
    page carries no details (iCIMS) use it to fetch only the postings they
    have not seen."""
    out: dict[str, Fetched] = {}
    with db.session() as s:
        bid = s.scalar(
            select(Board.id).where(
                Board.vendor == vendor, Board.board == board
            )
        )
        if bid is None:
            return out
        for j in s.scalars(select(Job).where(Job.board_id == bid)):
            out[j.url] = Fetched(
                vendor=vendor,
                board=board,
                title=j.title,
                company=j.company,
                location=j.location,
                url=j.url,
                posted_at=j.posted_at.isoformat() if j.posted_at else "",
                description=j.description or "",
            )
    return out


def default_fetcher(vendor: str, board: str) -> list[Fetched]:
    v = VENDORS[vendor]
    if v.uses_previous:
        return v.fetch(board, previous=previous_jobs(vendor, board))
    return v.fetch(board)


def parse_dt(s: str | None) -> datetime | None:
    """Vendors return ISO strings, RFC 822 dates, or nothing. -> naive UTC."""
    s = (s or "").strip()
    if not s:
        return None
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        try:
            d = parsedate_to_datetime(s)
        except (TypeError, ValueError):
            return None
    if d.tzinfo:
        d = d.astimezone(timezone.utc).replace(tzinfo=None)
    return d


def interval_for(b: Board) -> int:
    return b.sync_interval_min or config.DEFAULT_SYNC_INTERVAL_MIN


def claim_due(
    limit: int,
    now: datetime | None = None,
    slack_min: int = 0,
    exclude: frozenset = frozenset(),
    force: bool = False,
) -> list[int]:
    """Atomically lease up to `limit` due boards. Returns the ids this caller
    won.

    `force` ignores the schedule and takes every enabled board (to re-fetch
    everything now, e.g. after a parser fix).
    `slack_min` also takes boards that will be due within that many minutes.
    Needed for cron: a board synced at
    10:00 on a 60-minute interval is next due at ~10:00-10:06 (jitter), so a
    cron firing at 11:00 would otherwise
    skip it and every board would end up syncing every *other* hour."""
    now = now or utcnow()
    horizon = now + timedelta(minutes=slack_min)
    schedule = (Board.next_sync_at.is_(None)) | (Board.next_sync_at <= horizon)
    if force:
        schedule = Board.id.is_not(None)
    won: list[int] = []
    log.debug(
        "claiming up to %d boards (slack=%dm, forced=%s, excluded=%d)",
        limit,
        slack_min,
        force,
        len(exclude),
    )
    with db.session() as s:
        ids = list(
            s.scalars(
                select(Board.id)
                .where(Board.status == "enabled", schedule)
                .order_by(
                    Board.next_sync_at.is_(None).desc(), Board.next_sync_at
                )
                .limit(limit + len(exclude))
            )
        )
        for bid in ids:
            if bid in exclude:
                continue
            if len(won) >= limit:
                break
            res = s.execute(
                update(Board)
                .where(
                    Board.id == bid,
                    Board.status == "enabled",
                    schedule,
                )
                .values(next_sync_at=now + timedelta(minutes=LEASE_MIN))
            )
            if res.rowcount == 1:
                won.append(bid)
    log.debug("claimed %d boards", len(won))
    return won


def sync_board(board_id: int, fetcher: Fetcher | None = None) -> dict:
    """Sync one board now, regardless of schedule. Never raises for fetch
    failures."""
    fetcher = fetcher or default_fetcher
    with db.session() as s:
        b = s.get(Board, board_id)
        if not b:
            raise ServiceError("board not found", 404)
        vendor, slug = b.vendor, b.board
        run = SyncRun(board_id=board_id)
        s.add(run)
        s.flush()
        run_id = run.id

    jobs: list[Fetched] = []
    error: str | None = None
    gone = False
    started = time.monotonic()
    log.debug("sync start %s/%s", vendor, slug)
    try:
        jobs = fetcher(vendor, slug)
    except BoardGone:
        error, gone = "gone", True
    except requests.HTTPError as e:
        code = e.response.status_code if e.response is not None else 0
        error, gone = f"HTTP {code}", code in (404, 410)
    except Exception as e:  # one broken board must not kill the worker
        error = f"{type(e).__name__}: {e}"[:500]
        log.debug("sync of %s/%s crashed", vendor, slug, exc_info=True)
    took = time.monotonic() - started

    with db.session() as s:
        b = s.get(Board, board_id)
        run = s.get(SyncRun, run_id)
        now = utcnow()
        b.last_sync_at = run.finished_at = now
        if error is None:
            seen, new, closed = _apply_jobs(s, b, jobs, now)
            b.job_count, b.last_error, b.last_ok_at = seen, None, now
            b.consecutive_failures = b.consecutive_gone = 0
            b.next_sync_at = now + timedelta(
                minutes=interval_for(b) * random.uniform(1.0, 1.1)
            )
            run.ok, run.jobs_seen, run.jobs_new, run.jobs_closed = (
                True,
                seen,
                new,
                closed,
            )
            # (a vendor that could not name the company used the slug)
            if jobs and (not b.company_name or b.company_name == b.board):
                b.company_name = jobs[0].company[:255]
            if b.agency_override is None:  # an admin's decision wins
                b.is_agency = classify.is_agency(b.company_name, b.board)
            else:
                b.is_agency = b.agency_override
            log.debug(
                "sync ok %s/%s: %d jobs, %d new, %d closed in %.2fs",
                vendor,
                slug,
                seen,
                new,
                closed,
                took,
            )
        else:
            b.last_error = run.error = error
            log.info(
                "sync failed %s/%s: %s (failure #%d, %.2fs)",
                vendor,
                slug,
                error,
                b.consecutive_failures + 1,
                took,
            )
            if gone:
                b.consecutive_gone += 1
                if b.consecutive_gone >= config.GONE_DISABLE_AFTER:
                    b.status = "disabled"
                    log.warning(
                        "disabled %s/%s: gone %d times in a row",
                        vendor,
                        slug,
                        b.consecutive_gone,
                    )
                    s.execute(
                        update(Job)
                        .where(Job.board_id == b.id, Job.active == 1)
                        .values(active=False)
                    )
                    b.job_count = 0
            b.consecutive_failures += 1
            backoff = min(
                interval_for(b) * 2 ** min(b.consecutive_failures, 8),
                config.MAX_BACKOFF_MIN,
            )
            b.next_sync_at = now + timedelta(minutes=max(backoff, 15))
        return {
            "board_id": board_id,
            "vendor": vendor,
            "board": slug,
            "ok": error is None,
            "error": error,
            "jobs": run.jobs_seen,
            "new": run.jobs_new,
            "closed": run.jobs_closed,
            "status": b.status,
        }


FLUSH_EVERY = (
    400  # rows per database flush; bounds what one big board holds in memory
)


def _insert(s, b: Board, rows: list[Job]) -> int:
    """Insert new postings; returns how many could not be stored. Another
    thread can store the same posting (uid is unique across all boards)
    between our check and our insert. That one posting is skipped and logged;
    it must never fail the board, let alone the run."""
    if not rows:
        return 0
    try:
        with s.begin_nested():
            s.add_all(rows)
            s.flush()
        return 0
    except IntegrityError:
        log.info(
            "duplicate posting while storing %s/%s; storing one by one",
            b.vendor,
            b.board,
        )
    skipped = 0
    for r in rows:
        try:
            with s.begin_nested():
                s.add(r)
                s.flush()
        except IntegrityError:
            skipped += 1
            log.warning(
                "skipped posting %s of %s/%s: already stored (duplicate uid)",
                r.uid,
                b.vendor,
                b.board,
            )
            if r in s:
                s.expunge(r)
    return skipped


def _apply_jobs(
    s, b: Board, fetched: list[Fetched], now: datetime
) -> tuple[int, int, int]:
    # a vendor can list the same posting twice
    by_uid = {j.uid: j for j in fetched}
    # The old description is never read (it is replaced below), so it is not
    # loaded: for a big board that would be a second full copy in memory.
    existing = {
        j.uid: j
        for j in s.scalars(
            select(Job)
            .where(Job.board_id == b.id)
            .options(defer(Job.description))
        )
    }
    new = 0
    pending: list[Job] = []
    fresh: list[Job] = []  # new rows, added only once checked in flush()

    def flush() -> None:
        # Write what we have and let go of it: a board with thousands of
        # postings is stored in slices, not held whole.
        nonlocal new
        if fresh:
            # uid is unique across ALL boards, but `existing` holds only this
            # one's. Two boards can describe the same posting (the same
            # company listed under two slugs), and a concurrent sync of this
            # board may have stored it a moment ago. Whoever has it first
            # keeps it; inserting again would fail the whole sync.
            taken = set(
                s.scalars(
                    select(Job.uid).where(Job.uid.in_([r.uid for r in fresh]))
                )
            )
            rows = []
            for r in fresh:
                if r.uid in taken:
                    new -= 1
                    log.debug(
                        "posting %s of %s/%s is already stored by another "
                        "board",
                        r.uid,
                        b.vendor,
                        b.board,
                    )
                else:
                    rows.append(r)
            fresh.clear()
            s.flush()  # the updates of rows we already have, before inserts
            new -= _insert(s, b, rows)
            pending.extend(r for r in rows if r in s)
        s.flush()
        for row in pending:
            s.expunge(row)
        pending.clear()

    for uid, f in by_uid.items():
        row = existing.get(uid)
        if row:
            row.last_seen, row.active = now, True
            row.location = f.location[:500]
            if row.posted_at is None and (posted := parse_dt(f.posted_at)):
                row.posted_at, row.sort_at = posted, min(posted, now)
            row.workplace = classify.workplace(f.location, f.title)
            row.seniority = classify.seniority(f.title)
            row.country = classify.country(f.location)
            if f.description:  # keep the stored one if this fetch had none
                row.description = fit(f.description)
                row.visa = classify.visa(strip_data_uris(f.description))
                for col, val in salary.columns(
                    strip_data_uris(f.description)
                ).items():
                    setattr(row, col, val)
        else:
            posted = parse_dt(f.posted_at)
            row = Job(
                uid=uid,
                board_id=b.id,
                vendor=b.vendor,
                title=f.title[:500],
                company=f.company[:255],
                location=f.location[:500],
                url=f.url[:1000],
                posted_at=posted,
                sort_at=min(posted or now, now),
                workplace=classify.workplace(f.location, f.title),
                seniority=classify.seniority(f.title),
                country=classify.country(f.location),
                **salary.columns(strip_data_uris(f.description)),
                visa=classify.visa(strip_data_uris(f.description)),
                description=fit(f.description),
                first_seen=now,
                last_seen=now,
            )
            fresh.append(row)
            new += 1
            if len(fresh) + len(pending) >= FLUSH_EVERY:
                flush()
            continue
        pending.append(row)
        if len(pending) >= FLUSH_EVERY:
            flush()
    flush()
    closed = 0
    for uid, row in existing.items():
        if uid not in by_uid and row.active:
            row.active = False
            closed += 1
    return len(by_uid), new, closed


def _record_crash(board_id: int, e: Exception) -> None:
    """A board whose result could not be stored is marked failed and backed
    off like any other failure, so it is neither lost nor retried in a loop."""
    try:
        with db.session() as s:
            b = s.get(Board, board_id)
            if b:
                now = utcnow()
                b.last_sync_at, b.consecutive_failures = (
                    now,
                    b.consecutive_failures + 1,
                )
                b.last_error = f"{type(e).__name__}: {e}"[:500]
                backoff = min(
                    interval_for(b) * 2 ** min(b.consecutive_failures, 8),
                    config.MAX_BACKOFF_MIN,
                )
                b.next_sync_at = now + timedelta(minutes=max(backoff, 15))
    except Exception:
        log.exception("could not record the failure of board %s", board_id)


def _sync_batch(ids, workers, fetcher) -> list[dict]:
    """sync_many for the long-running loops: whatever goes wrong with this
    batch is logged and the loop carries on with the next one."""
    try:
        return sync_many(ids, workers, fetcher)
    except Exception:
        log.exception("sync of a batch of %d boards failed", len(ids))
        return [
            {
                "board_id": i,
                "ok": False,
                "error": "batch failed",
                "jobs": 0,
                "new": 0,
                "closed": 0,
            }
            for i in ids
        ]


def sync_many(
    ids,
    workers: int = config.SYNC_WORKERS,
    fetcher: Fetcher | None = None,
    background: bool = False,
    known: dict | None = None,
) -> list[dict]:
    """Sync these boards in parallel on a thread pool. `ids` may be a dict
    {board id: jobs already fetched}, in which
    case those boards are stored from the jobs in hand instead of being fetched
    again. With `background` the work
    runs on a daemon thread and this returns at once (what a web request
    wants)."""
    known = (
        known if known is not None else (ids if isinstance(ids, dict) else {})
    )
    ids = list(ids)

    def one(i: int) -> dict:
        jobs = known.pop(i, None)  # let go of them as soon as they are stored
        try:
            return sync_board(
                i, (lambda v, b: jobs) if jobs is not None else fetcher
            )
        except Exception as e:
            # One board that cannot be stored must not end the run for the
            # thousands of others waiting behind it.
            log.exception("sync of board %s crashed", i)
            _record_crash(i, e)
            return {
                "board_id": i,
                "ok": False,
                "error": f"{type(e).__name__}: {e}"[:500],
                "jobs": 0,
                "new": 0,
                "closed": 0,
            }

    def go() -> list[dict]:
        pool = max(1, min(workers, len(ids)))
        log.debug("syncing %d boards on %d threads", len(ids), pool)
        started = time.monotonic()
        with ThreadPoolExecutor(pool, thread_name_prefix="sync") as ex:
            res = list(ex.map(one, ids))
        if res:
            log.info(
                "synced %d boards in %.1fs: %d ok, %d failed, %d jobs, %d new",
                len(res),
                time.monotonic() - started,
                sum(r["ok"] for r in res),
                sum(not r["ok"] for r in res),
                sum(r["jobs"] or 0 for r in res),
                sum(r["new"] or 0 for r in res),
            )
        return res

    if background:
        threading.Thread(
            target=go, name="jobmcp-sync-new", daemon=True
        ).start()
        return []
    return go()


def start_background(workers: int = config.SYNC_WORKERS) -> threading.Thread:
    """Sync everything that is due, on a daemon thread. Safe next to the
    scheduler: boards are leased."""

    def go():
        try:
            res = run_due(workers, until_empty=True)
            log.info("background sync finished: %d boards", len(res))
        except Exception:
            log.exception("background sync failed")

    t = threading.Thread(target=go, name="jobmcp-sync-due", daemon=True)
    t.start()
    return t


def run_due(
    workers: int = config.SYNC_WORKERS,
    batch: int = 200,
    fetcher: Fetcher | None = None,
    slack_min: int = 0,
    until_empty: bool = False,
    force: bool = False,
) -> list[dict]:
    """Sync due boards. `until_empty` keeps claiming batches until nothing is
    due (what a cron run wants)."""
    results: list[dict] = []
    done: set[int] = (
        set()
        # a short-interval board could fall inside the slack window again right
        # after syncing
    )
    while True:
        ids = claim_due(
            batch, slack_min=slack_min, exclude=frozenset(done), force=force
        )
        if not ids:
            return results
        done.update(ids)
        results += _sync_batch(ids, workers, fetcher)
        if not until_empty:
            return results


def sync_all_state() -> dict | None:
    """The latest "sync every enabled board" run, as the admin page shows it
    (None if there never was one)."""
    t = tasks.latest("sync_all")
    if not t:
        return None
    p = t["progress"]
    return {
        "state": {"queued": "running", "running": "running"}.get(
            t["state"], t["state"]
        ),
        "total": p.get("total", 0),
        "done": p.get("done", 0),
        "ok": p.get("ok", 0),
        "failed": p.get("failed", 0),
        "jobs": p.get("jobs", 0),
        "new": p.get("new", 0),
        "started_at": t["started_at"] or t["created_at"],
        "finished_at": t["finished_at"],
        "error": t["error"],
        "waiting_for_worker": t["state"] == "queued",
    }


def request_all(by: int | None = None) -> dict:
    """Refresh every enabled board now, whatever its schedule. The web service
    only queues it; the worker does it. One at a time."""
    with db.session() as s:
        total = (
            s.scalar(
                select(func.count())
                .select_from(Board)
                .where(Board.status == "enabled")
            )
            or 0
        )
    tasks.enqueue("sync_all", by=by, progress={"total": total})
    return sync_all_state()


def run_all_task(
    payload: dict,
    ctx: tasks.Context,
    workers: int = config.SYNC_WORKERS,
    fetcher: Fetcher | None = None,
) -> dict:
    """The worker's side of `request_all`. Boards are taken in small batches
    through the same lease as the scheduler, so it is safe next to it (a board
    someone else is syncing is skipped) and progress is steady."""
    done: set[int] = set()
    state = {"ok": 0, "failed": 0, "jobs": 0, "new": 0}
    started = time.monotonic()
    log.info("sync of all %d enabled boards started", ctx.state.get("total"))
    while True:
        ids = claim_due(
            max(workers * 4, 16), exclude=frozenset(done), force=True
        )
        if not ids:
            break
        done.update(ids)
        res = _sync_batch(ids, workers, fetcher)
        state["ok"] += sum(r["ok"] for r in res)
        state["failed"] += sum(not r["ok"] for r in res)
        state["jobs"] += sum(r["jobs"] or 0 for r in res)
        state["new"] += sum(r["new"] or 0 for r in res)
        ctx.progress(
            done=len(done),
            # boards added meanwhile
            total=max(ctx.state.get("total", 0), len(done)),
            **state,
        )
    ctx.progress(
        done=len(done), total=max(ctx.state.get("total", 0), len(done))
    )
    log.info(
        "sync of all boards finished: %d boards, %d ok, %d failed in %.0fs",
        len(done),
        state["ok"],
        state["failed"],
        time.monotonic() - started,
    )
    return state


def request_board(board_id: int, by: int | None = None) -> dict:
    """Sync one board now, in the worker. -> the queued task."""
    with db.session() as s:
        if not s.get(Board, board_id):
            raise ServiceError("board not found", 404)
    return tasks.enqueue("sync_board", {"board_id": board_id}, by=by)


def run_board_task(payload: dict, ctx: tasks.Context) -> dict:
    return sync_board(payload["board_id"])


def request_boards(ids: list[int], by: int | None = None) -> dict | None:
    """Sync these boards soon, in the worker (what adding a board does)."""
    ids = list(ids)
    return tasks.enqueue("sync_boards", {"ids": ids}, by=by) if ids else None


def run_boards_task(payload: dict, ctx: tasks.Context) -> dict:
    res = sync_many(payload["ids"])
    return {
        "boards": len(res),
        "ok": sum(r["ok"] for r in res),
        "failed": sum(not r["ok"] for r in res),
    }


def run_forever(
    stop: threading.Event,
    workers: int = config.SYNC_WORKERS,
    batch: int = 200,
    poll_seconds: int = 30,
    fetcher: Fetcher | None = None,
) -> None:
    log.info(
        "sync worker started (workers=%d, poll=%ds)", workers, poll_seconds
    )
    while not stop.is_set():
        try:
            results = run_due(workers, batch, fetcher)
            if results:
                # more may be due; don't sleep while there's a backlog
                continue
        except Exception:
            log.exception("sync tick failed")
        stop.wait(poll_seconds)
