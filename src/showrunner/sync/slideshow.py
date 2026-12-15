# SPDX-License-Identifier: AGPL-3.0-or-later
"""The slideshow step of a pass: look at the photos of the albums not looked at yet.

A photo is downloaded from Immich and looked at in the worker process (about a second for a
large one), so a large library is looked at over several passes, as videos are for artwork: each
pass stops after its time budget, and an album with photos still to look at is not stamped, so
that the next quick pass comes back to it.

Photos are looked at in full size when the key may download them; otherwise, and for HEIC or RAW
when Immich makes no full-size pictures, the preview of Immich is what there is.

The embedding of a photo needs the CLIP model, and how it is turned (to level its horizon,
D-134) the model of GeoCalib, each downloaded on the first photo that needs it. Without one (no
data folder, no network) a photo is looked at all the same and gets what is missing on a later
full pass, once the model is there."""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from uuid import UUID

from showrunner.artwork.jobs import PHOTO_AT
from showrunner.artwork.select import FrameLook
from showrunner.artwork.worker import ArtworkWorker, photo_look_task, shared_worker
from showrunner.immich.client import ImmichClient, ImmichError, ImmichUnreachableError
from showrunner.immich.models import Album, Asset
from showrunner.slideshow.content import is_junk
from showrunner.slideshow.embed import unpack
from showrunner.slideshow.horizon import Horizon
from showrunner.slideshow.models import CLIP, GEOCALIB, ensure
from showrunner.slideshow.photos import PhotoError, PhotoLook, look_version
from showrunner.slideshow.plan import PlanPhoto
from showrunner.store.models import PhotoLookRow
from showrunner.store.registry import Registry

log = logging.getLogger(__name__)

PREVIEW_SHARE = 0.9
"""A picture with a long side below this share of the photo's is a preview, not the photo."""


@dataclass
class SlideshowContext:
    """What the slideshow step needs. The slow work runs in the worker process."""

    full: bool
    """The key may download: photos are looked at in full size."""
    data_dir: Path | None = None
    """Where models are kept; without it photos get no embeddings."""
    budget_seconds: float = 240.0
    worker: ArtworkWorker = field(default_factory=shared_worker)
    clock: Callable[[], float] = time.monotonic

    async def model(self) -> Path | None:
        """The CLIP model, downloaded when it is missing; None when it can not be had now."""
        return await ensure(CLIP, self.data_dir)

    async def horizon_model(self) -> Path | None:
        """The model of GeoCalib, downloaded when it is missing; None when it can not be had."""
        return await ensure(GEOCALIB, self.data_dir)

    async def look(
        self, asset_id: UUID, content: bytes, model: Path | None, horizon_model: Path | None = None
    ) -> tuple[PhotoLook, bytes | None, Horizon | None]:
        """The look of a photo, its embedding (with the CLIP model) and how it is turned (with
        the model of GeoCalib). Raises PhotoError."""
        data, embedding, horizon = await self.worker.run(
            photo_look_task,
            str(asset_id),
            content,
            str(model) if model is not None else None,
            str(horizon_model) if horizon_model is not None else None,
        )
        found = PhotoLook.from_dict(data)
        if found is None:  # pragma: no cover - the worker runs the same code
            raise PhotoError("the worker made a look of another version")
        return found, embedding, Horizon.from_dict(horizon)


@dataclass
class PhotoReport:
    looked: int = 0
    unreadable: int = 0
    # Photos that came smaller than they are: previews instead of the photos.
    previews: int = 0
    # Photos looked at without an embedding, or without how they are turned: the model is not
    # there.
    without_embedding: int = 0
    without_horizon: int = 0
    # Albums with photos still to look at, and how many.
    waiting: dict[UUID, int] = field(default_factory=dict)
    # The photos of each album read, as Immich gave them.
    photos: dict[UUID, list[Asset]] = field(default_factory=dict)

    @property
    def incomplete(self) -> set[UUID]:
        return set(self.waiting)


class _Model:
    """A model, asked for once per pass and only when a photo needs it."""

    def __init__(self, ask: Callable[[], Awaitable[Path | None]]) -> None:
        self._ask = ask
        self._asked = False
        self.path: Path | None = None

    async def get(self) -> Path | None:
        if not self._asked:
            self._asked = True
            self.path = await self._ask()
        return self.path


async def look_at_photos(
    immich: ImmichClient,
    albums: Sequence[Album],
    registry: Registry,
    context: SlideshowContext,
) -> PhotoReport:
    """Look at the photos of `albums` that have no look of this version for their checksum, or no
    embedding (or measure of how they are turned) of the current model while it is there. Raises
    ImmichError when an album can not be listed (the pass stops, as for videos)."""
    report = PhotoReport()
    photos = report.photos
    for album in albums:
        photos[album.id] = [photo async for photo in immich.album_photos(album.id)]
    ids = {photo.id for every in photos.values() for photo in every}
    rows = await registry.photo_looks(ids)
    version = look_version()
    model = _Model(context.model)
    horizon_model = _Model(context.horizon_model)
    started = context.clock()
    done: set[UUID] = set()
    stopped = False
    for album in albums:
        for photo in photos[album.id]:
            row = rows.get(photo.id)
            checksum = photo_key(photo)
            if photo.id in done:
                continue
            fresh = _fresh(row, checksum, version)
            if fresh and (row is None or row.failed or (_embedded(row) and _measured(row))):
                continue
            if fresh and not await _can_complete(row, model, horizon_model):
                continue  # only what a missing model gives is missing
            if stopped or context.clock() - started >= context.budget_seconds:
                stopped = True
                if not fresh:
                    report.waiting[album.id] = report.waiting.get(album.id, 0) + 1
                continue
            path = await model.get()
            horizon_path = await horizon_model.get()
            try:
                content, _ = await immich.photo(photo.id, full=context.full, edited=photo.is_edited)
                found, embedding, horizon = await context.look(
                    photo.id, content, path, horizon_path
                )
            except ImmichError as exc:
                if _transient(exc):
                    # Not the photo's fault: it is tried again on the next pass.
                    log.warning("photos: Immich could not give a photo, the rest waits: %s", exc)
                    stopped = True
                    if not fresh:
                        report.waiting[album.id] = report.waiting.get(album.id, 0) + 1
                    continue
                log.warning("photo %s could not be read for slideshows: %s", photo.id, exc)
                found, embedding, horizon = None, None, None
            except PhotoError as exc:
                log.warning("photo %s could not be read for slideshows: %s", photo.id, exc)
                found, embedding, horizon = None, None, None
            if found is None:
                report.unreadable += 1
                await registry.save_photo_look(photo.id, checksum, version, {}, failed=True)
            else:
                report.looked += 1
                if _is_preview(found, photo):
                    report.previews += 1
                if embedding is None:
                    report.without_embedding += 1
                if horizon is None:
                    report.without_horizon += 1
                await registry.save_photo_look(
                    photo.id,
                    checksum,
                    version,
                    found.to_dict(),
                    embedding=embedding,
                    embedding_model=CLIP.id if embedding is not None else None,
                    horizon=horizon.to_dict() if horizon is not None else None,
                    horizon_model=GEOCALIB.id if horizon is not None else None,
                )
            done.add(photo.id)
            # Each look is kept at once: the work of a long pass is not lost if it stops.
            await registry.commit()
    return report


def plan_inputs(photos: Sequence[Asset], rows: Mapping[UUID, PhotoLookRow]) -> list[PlanPhoto]:
    """The photos of an album as the cut list needs them: those looked at, by this version and
    for their checksum, and readable. The embedding goes along when it is of the current model."""
    version = look_version()
    result: list[PlanPhoto] = []
    for photo in photos:
        row = rows.get(photo.id)
        if row is None or row.failed or not _fresh(row, photo_key(photo), version):
            continue
        look = PhotoLook.from_dict(row.look)
        if look is None:
            continue
        embedding = (
            unpack(row.embedding)
            if row.embedding is not None and row.embedding_model == CLIP.id
            else None
        )
        horizon = Horizon.from_dict(row.horizon) if _measured(row) else None
        exif = photo.exif_info
        result.append(
            PlanPhoto(
                asset_id=photo.id,
                taken=photo.local_date_time.replace(tzinfo=None),
                look=look,
                latitude=exif.latitude if exif else None,
                longitude=exif.longitude if exif else None,
                embedding=embedding,
                edit=(photo.thumbhash or "edited") if photo.is_edited else "",
                city=(exif.city or "") if exif else "",
                country=(exif.country or "") if exif else "",
                horizon=horizon,
            )
        )
    return result


def artwork_frames(photos: Sequence[Asset], rows: Mapping[UUID, PhotoLookRow]) -> list[FrameLook]:
    """The photos of an album as frames for its pictures (D-114), when it has no videos to draw
    them from: those looked at, without screenshots and documents (as slideshows leave them
    out), at `PHOTO_AT`."""
    frames: list[FrameLook] = []
    for photo in plan_inputs(photos, rows):
        frame = photo.look.frame
        if photo.embedding is not None and not frame.faces and is_junk(photo.embedding):
            continue
        frames.append(replace(frame, at=PHOTO_AT))
    return frames


def photo_key(photo: Asset) -> str:
    """What the look of a photo is kept for: its file, and its edit in Immich when it has one
    (the thumbhash changes with each edit and comes back when the edit is undone)."""
    checksum = photo.checksum or ""
    return f"{checksum}/{photo.thumbhash or ''}" if photo.is_edited else checksum


def _embedded(row: PhotoLookRow) -> bool:
    return row.embedding_model == CLIP.id


def _measured(row: PhotoLookRow) -> bool:
    return row.horizon_model == GEOCALIB.id and Horizon.from_dict(row.horizon) is not None


async def _can_complete(row: PhotoLookRow | None, clip: _Model, geocalib: _Model) -> bool:
    """Whether a photo looked at, but without its embedding or its measure, can get what it
    lacks now: a model for it is there."""
    if row is None:
        return True
    if not _embedded(row) and await clip.get() is not None:
        return True
    return not _measured(row) and await geocalib.get() is not None


def _fresh(row: PhotoLookRow | None, checksum: str, version: int) -> bool:
    return row is not None and row.checksum == checksum and row.version == version


def _transient(exc: ImmichError) -> bool:
    """An error of Immich or of the way to it, not of the photo: worth another try later."""
    if isinstance(exc, ImmichUnreachableError) or exc.status is None:
        return True
    return exc.status >= 500 or exc.status in (401, 403, 429)


def _is_preview(look: PhotoLook, photo: Asset) -> bool:
    side = max(photo.width or 0, photo.height or 0)
    return side > 0 and look.given_side < side * PREVIEW_SHARE


__all__ = ["PhotoReport", "SlideshowContext", "artwork_frames", "look_at_photos", "plan_inputs"]
