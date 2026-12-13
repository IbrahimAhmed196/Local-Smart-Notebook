"""Guard against concurrent edits and regeneration of ONE presentation (JOB-08).

Three things can write a presentation's `deck` / `outline` / `file_path`: the background generation (run_generation),
a single-slide regeneration (JOB-06) and a user edit. Two of them at once would silently overwrite each other (the
runner stores the whole deck at every checkpoint), so this module lets exactly ONE of them run per presentation:

* `exclusive(id, operation)`  - the running operation of a presentation; a second one is refused at once with
                                PresentationBusy (the API answers 409), it never waits.
* `ensure_finished(p)`        - nothing may be edited or regenerated while the row is PENDING, RUNNING or CANCELLING.
* `ensure_unchanged(p, token)` - optimistic check for edits: the client sends the `updated_at` it last read; when the row
                                moved on (a regeneration finished, another edit), PresentationConflict (409) is raised
                                instead of overwriting. `updated_at` is refreshed by every runner write, so no new column
                                is needed.
* `edit_guard(...)`           - all of the above for one request: take the lock, reload the row, check it, yield it.

Scope: the lock lives in this process. That is enough while the API and its background jobs run in ONE server process
(the way fail_interrupted_jobs and the in-memory cancel events already assume). With several worker processes the same
rule needs a database column (a `revision` / `locked_by` updated with `UPDATE ... WHERE`), see the note in the README.
"""

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime

from sqlalchemy.orm import Session

from app.database.models import Presentation, PresentationStatus


class PresentationBusy(Exception):
    """Another operation is running on this presentation. Map to HTTP 409; the client may try again later."""


class PresentationConflict(Exception):
    """The presentation changed after the client read it. Map to HTTP 409; the client must reload first."""


_registry = threading.Lock()
_active: dict[int, str] = {}
_outcomes: dict[int, dict] = {}


def record_outcome(presentation_id: int, operation: str, error: str | None) -> None:
    """Remember how the last background operation of a presentation ended (kept in memory, for the status endpoint:
    a regeneration does not change the row's status, so the client needs this to learn that it failed)."""
    with _registry:
        _outcomes[presentation_id] = {
            "operation": operation,
            "ok": error is None,
            "error": error,
            "finished_at": datetime.utcnow().isoformat(timespec="seconds"),
        }


def last_outcome(presentation_id: int) -> dict | None:
    with _registry:
        outcome = _outcomes.get(presentation_id)
        return dict(outcome) if outcome else None


def active_operation(presentation_id: int) -> str | None:
    """The name of the operation running on this presentation now, or None (for status endpoints and tests)."""
    with _registry:
        return _active.get(presentation_id)


@contextmanager
def exclusive(presentation_id: int, operation: str) -> Iterator[None]:
    """Hold the presentation for `operation` until the block ends (also when it raises). Never waits."""
    with _registry:
        running = _active.get(presentation_id)
        if running is not None:
            raise PresentationBusy(f"Presentation {presentation_id} is busy: {running} is running.")
        _active[presentation_id] = operation
    try:
        yield
    finally:
        with _registry:
            _active.pop(presentation_id, None)


def ensure_finished(p: Presentation) -> None:
    if p.status in (PresentationStatus.PENDING, PresentationStatus.RUNNING, PresentationStatus.CANCELLING):
        raise PresentationBusy(f"Presentation {p.id} is still being generated (or being cancelled).")


def ensure_unchanged(p: Presentation, expected_updated_at: datetime | None) -> None:
    """Skipped when the caller sends no token (a server-side caller that holds the lock anyway)."""
    if expected_updated_at is not None and p.updated_at != expected_updated_at:
        raise PresentationConflict(f"Presentation {p.id} changed since it was read; reload it and try again.")


@contextmanager
def edit_guard(
    db: Session,
    presentation_id: int,
    operation: str = "edit",
    *,
    expected_updated_at: datetime | None = None,
) -> Iterator[Presentation]:
    """One request that changes a presentation: lock it, reload the row, check it, yield it.

    Raises LookupError (no such row), PresentationBusy or PresentationConflict. The caller changes the row and commits
    inside the block; the lock is released when the block ends."""
    with exclusive(presentation_id, operation):
        p = db.get(Presentation, presentation_id)
        if p is None:
            raise LookupError(f"Presentation {presentation_id} not found.")
        db.refresh(p)  # this session may have read the row before another operation finished
        ensure_finished(p)
        ensure_unchanged(p, expected_updated_at)
        yield p
