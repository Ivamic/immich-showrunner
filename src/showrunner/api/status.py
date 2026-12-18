# SPDX-License-Identifier: AGPL-3.0-or-later
"""The state of the sync for the page, and a pass on request."""

from datetime import datetime

from fastapi import APIRouter, Request
from pydantic import BaseModel

from showrunner import __version__
from showrunner.api.auth import CurrentUser
from showrunner.scheduler import State

router = APIRouter()


class SkipOut(BaseModel):
    album: str
    file: str
    reason: str


class ForeignOut(BaseModel):
    path: str
    detail: str


class ActivityOut(BaseModel):
    step: str
    """immich, photos, music, plan, files, draw or tell (`showrunner.progress.Step`)."""
    done: int
    total: int
    detail: str


class Status(BaseModel):
    version: str
    running: bool
    ok: bool | None
    error: str
    errors: list[str]
    held: bool
    held_links_removed: int
    held_links_before: int
    shows: int
    targets: list[str]
    jellyfin_pending: int
    kodi_pending: int
    kodi_offline: bool
    created: int
    replaced: int
    removed: int
    last_sync_at: datetime | None
    last_full_sync_at: datetime | None
    sync_interval_seconds: int
    skipped: list[SkipOut]
    pictures_failed: list[str]
    foreign: list[ForeignOut]
    slideshows_drawn: int
    slideshows_waiting: int
    music_waiting: int = 0
    """Pieces of music still to be looked at: no slideshow is drawn until they are."""
    photos_waiting: int = 0
    """Photos still to be looked at: a year is drawn once all its photos are."""
    slideshows_for_photos: int = 0
    slideshows_for_music: int = 0
    draws_from: datetime | None = None
    """When the hours for drawing begin, if slideshows wait for them."""
    activity: ActivityOut | None = None
    """What the pass running does now."""


class SyncRequest(BaseModel):
    # Carry out a mass removal that the last pass held.
    force: bool = False


def state_of(request: Request) -> State:
    state: State = request.app.state.status
    return state


@router.get("/status")
async def status(request: Request, user: CurrentUser) -> Status:
    s = state_of(request)
    return Status(
        version=__version__,
        running=s.running,
        ok=s.last_ok,
        error=s.last_error,
        errors=s.errors,
        held=s.held,
        held_links_removed=s.held_links_removed,
        held_links_before=s.held_links_before,
        shows=s.shows,
        targets=s.targets,
        jellyfin_pending=s.jellyfin_pending,
        kodi_pending=s.kodi_pending,
        kodi_offline=s.kodi_offline,
        created=s.created,
        replaced=s.replaced,
        removed=s.removed,
        last_sync_at=s.last_sync_at,
        last_full_sync_at=s.last_full_sync_at,
        sync_interval_seconds=request.app.state.settings.sync_interval_seconds,
        skipped=[SkipOut(album=x.album, file=x.file, reason=x.reason) for x in s.skipped],
        pictures_failed=s.pictures_failed,
        foreign=[ForeignOut(path=x.path, detail=x.detail) for x in s.foreign],
        slideshows_drawn=s.slideshows_drawn,
        slideshows_waiting=s.slideshows_waiting,
        music_waiting=s.music_waiting,
        photos_waiting=s.photos_waiting,
        slideshows_for_photos=s.slideshows_for_photos,
        slideshows_for_music=s.slideshows_for_music,
        draws_from=s.draws_from,
        activity=(
            ActivityOut(step=a.step.value, done=a.done, total=a.total, detail=a.detail)
            if (a := s.activity) is not None and s.running
            else None
        ),
    )


@router.post("/sync", status_code=202)
async def sync_now(body: SyncRequest, request: Request, user: CurrentUser) -> dict[str, bool]:
    """A full pass right away (after the one that runs, if any)."""
    state_of(request).request(force=body.force)
    return {"queued": True}
