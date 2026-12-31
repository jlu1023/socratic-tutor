"""One writer at a time.

Several Study Desk tabs run the engine at once, and every write is read, change, replace. Without
this, two `record` calls in the same moment lost rows from the record log or crashed half-way.
The lock is held by the operating system, so a process that dies lets go.
"""
from __future__ import annotations

import contextlib
import hashlib
import os
import tempfile
import time
from pathlib import Path

from .cache import cache_dir

WAIT_SECONDS = 60


class Busy(Exception):
    """Another process held the lock for the whole wait."""


@contextlib.contextmanager
def writing(root: Path, wait: float = WAIT_SECONDS):
    """Hold the vault's write lock, waiting for whoever has it. Kept outside the vault."""
    key = hashlib.sha1(os.path.normcase(str(Path(root).resolve())).encode("utf-8")).hexdigest()[:16]
    folder = cache_dir() or Path(tempfile.gettempdir())     # per user, so nobody else can hold it
    folder.mkdir(parents=True, exist_ok=True)
    f = open(folder / f"vault-learning-{key}.lock", "a+b")
    try:
        end = time.monotonic() + wait
        while True:
            try:
                _take(f)
                break
            except OSError:
                if time.monotonic() > end:
                    raise Busy("another session is still saving: nothing was written, try again") from None
                time.sleep(0.05)
        try:
            yield
        finally:
            _give(f)
    finally:
        f.close()


if os.name == "nt":
    import msvcrt

    def _take(f) -> None:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)

    def _give(f) -> None:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def _take(f) -> None:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _give(f) -> None:
        fcntl.flock(f, fcntl.LOCK_UN)
