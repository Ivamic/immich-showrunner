# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a pass is doing now, for the status page: each step of the pass says it here, and
whoever watches the pass (the scheduler) keeps the last word. Without a watcher nothing is kept,
so the steps cost nothing in tests and on the command line."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from enum import StrEnum


class Step(StrEnum):
    IMMICH = "immich"  # reading the albums of Immich
    PHOTOS = "photos"  # looking at photos for slideshows
    MUSIC = "music"  # looking at pieces of music
    PLAN = "plan"  # choosing and ordering the photos of slideshows
    FILES = "files"  # writing the files of a target
    DRAW = "draw"  # drawing a slideshow
    TELL = "tell"  # telling a media server


@dataclass(frozen=True)
class Activity:
    step: Step
    done: int = 0
    total: int = 0
    detail: str = ""


Watcher = Callable[[Activity], None]

_watcher: ContextVar[Watcher | None] = ContextVar("showrunner_progress", default=None)


def step(kind: Step, done: int = 0, total: int = 0, detail: str = "") -> None:
    """Say what the pass does now."""
    watcher = _watcher.get()
    if watcher is not None:
        watcher(Activity(kind, done, total, detail))


@contextmanager
def watched(watcher: Watcher) -> Iterator[None]:
    """Hand the steps said within to `watcher`."""
    token = _watcher.set(watcher)
    try:
        yield
    finally:
        _watcher.reset(token)
