# SPDX-License-Identifier: AGPL-3.0-or-later
"""The slideshow step of a pass: look at the photos of the albums not looked at yet.

A photo is downloaded from Immich and looked at in the worker process (about a second for a
large one), so a large library is looked at over several passes, as videos are for artwork: each
pass stops after its time budget, and an album with photos still to look at is not stamped, so
that the next quick pass comes back to it.

Photos are looked at in full size when the key may download them; otherwise, and for HEIC or RAW
when Immich makes no full-size pictures, the preview of Immich is what there is.

The embedding of a photo needs the CLIP model, how it is turned (to level its horizon, D-134)
the model of GeoCalib, and its SigLIP 2 vector (what it is worth, D-129) that model, each
downloaded on the first photo that needs it. Without one (no data folder, no network) a photo is
looked at all the same and gets what is missing on a later full pass, once the model is there:
then only the missing model is run, what the others told is kept."""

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
from showrunner.progress import Step, step
from showrunner.slideshow.content import is_junk
from showrunner.slideshow.embed import unpack
from showrunner.slideshow.horizon import Horizon
from showrunner.slideshow.models import CLIP, GEOCALIB, SIGLIP2, ensure
from showrunner.slideshow.photos import PhotoError, PhotoLook, look_version
from showrunner.slideshow.plan import PlanPhoto, shot_of
from showrunner.slideshow.quality import unpack as unpack_vector
from showrunner.store.models import PhotoLookRow
from showrunner.store.registry import Registry

log = logging.getLogger(__name__)

PREVIEW_SHARE = 0.9
"""A picture with a long side below this share of the photo's is a preview, not the photo."""


@dataclass(frozen=True)
class LookModels:
    """The models a photo is looked at with; one left out is not run."""

    clip: Path | None = None
    geocalib: Path | None = None
    siglip: Path | None = None

    @property
    def empty(self) -> bool:
        return self.clip is None and self.geocalib is None and self.siglip is None


@dataclass(frozen=True)
class Looked:
    """What looking at a photo told: its look, and what each model given told of it."""

    look: PhotoLook
    embedding: bytes | None = None
    horizon: Horizon | None = None
    vector: bytes | None = None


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

    async def vector_model(self) -> Path | None:
        """The model of SigLIP 2, downloaded when it is missing; None when it can not be had."""
        return await ensure(SIGLIP2, self.data_dir)

    async def look(self, asset_id: UUID, content: bytes, models: LookModels) -> Looked:
        """The look of a photo and what each of `models` tells of it. Raises PhotoError."""

        def path(model: Path | None) -> str | None:
            return str(model) if model is not None else None

        data = await self.worker.run(
            photo_look_task,
            str(asset_id),
            content,
            path(models.clip),
            path(models.geocalib),
            path(models.siglip),
        )
        found = PhotoLook.from_dict(data["look"])
        if found is None:  # pragma: no cover - the worker runs the same code
            raise PhotoError("the worker made a look of another version")
        return Looked(found, data["embedding"], Horizon.from_dict(data["horizon"]), data["vector"])


@dataclass
class PhotoReport:
    looked: int = 0
    unreadable: int = 0
    # Photos that came smaller than they are: previews instead of the photos.
    previews: int = 0
    # Photos looked at without an embedding, without how they are turned, or without their
    # SigLIP 2 vector: the model is not there.
    without_embedding: int = 0
    without_horizon: int = 0
    without_vector: int = 0
    # Albums with photos still to look at, and how many: not looked at, or lacking what a model
    # there tells (D-142).
    waiting: dict[UUID, int] = field(default_factory=dict)
    # Those photos of each album: a slideshow of their time waits for them (D-142).
    unfinished: dict[UUID, set[UUID]] = field(default_factory=dict)
    # The photos of each album read, as Immich gave them.
    photos: dict[UUID, list[Asset]] = field(default_factory=dict)

    @property
    def incomplete(self) -> set[UUID]:
        return set(self.waiting)

    @property
    def left(self) -> int:
        """Photos still to look at, in all the albums read."""
        return sum(self.waiting.values())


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
    """Look at the photos of `albums` that have no look of this version for their checksum, or lack
    what a model tells (embedding, how they are turned, vector) while the model is there; the
    years with the fewest such photos first, so that their slideshows are ready one after
    another rather than all at the end (D-142). Raises ImmichError when an album can not be
    listed (the pass stops, as for videos)."""
    report = PhotoReport()
    photos = report.photos
    for album in albums:
        photos[album.id] = [photo async for photo in immich.album_photos(album.id)]
    ids = {photo.id for every in photos.values() for photo in every}
    rows = await registry.photo_looks(ids)
    version = look_version()
    clip = _Model(context.model)
    geocalib = _Model(context.horizon_model)
    siglip = _Model(context.vector_model)
    # What each photo needs: all of it (None) or what the models there tell of it.
    work: dict[tuple[UUID, int], list[tuple[Album, Asset, LookModels | None]]] = {}
    order: list[tuple[UUID, int]] = []
    for album in albums:
        for photo in photos[album.id]:
            row = rows.get(photo.id)
            had = row if row is not None and _fresh(row, photo_key(photo), version) else None
            need: LookModels | None = None
            if had is not None:
                if had.failed:
                    continue
                need = await _missing(had, clip, geocalib, siglip)
                if need.empty:
                    continue  # nothing is missing, or only what a model not there tells
            key = (album.id, photo.local_date_time.year)
            if key not in work:
                order.append(key)
            work.setdefault(key, []).append((album, photo, need))
    order.sort(key=lambda key: (len(work[key]), -key[1]))
    total = sum(len(every) for every in work.values())
    started = context.clock()
    done: set[UUID] = set()
    stopped = False

    def unfinished(album: Album, photo: Asset) -> None:
        report.waiting[album.id] = report.waiting.get(album.id, 0) + 1
        report.unfinished.setdefault(album.id, set()).add(photo.id)

    for key in order:
        for album, photo, need in work[key]:
            row = rows.get(photo.id)
            checksum = photo_key(photo)
            if photo.id in done:
                continue
            had = row if need is not None else None
            if stopped or context.clock() - started >= context.budget_seconds:
                stopped = True
                unfinished(album, photo)
                continue
            step(Step.PHOTOS, len(done), total, album.album_name)
            models = need if need is not None else LookModels()
            if had is None:
                models = LookModels(await clip.get(), await geocalib.get(), await siglip.get())
            try:
                content, _ = await immich.photo(photo.id, full=context.full, edited=photo.is_edited)
                looked: Looked | None = await context.look(photo.id, content, models)
            except ImmichError as exc:
                if _transient(exc):
                    # Not the photo's fault: it is tried again on the next pass.
                    log.warning("photos: Immich could not give a photo, the rest waits: %s", exc)
                    stopped = True
                    unfinished(album, photo)
                    continue
                log.warning("photo %s could not be read for slideshows: %s", photo.id, exc)
                looked = None
            except PhotoError as exc:
                log.warning("photo %s could not be read for slideshows: %s", photo.id, exc)
                looked = None
            if looked is None:
                report.unreadable += 1
                await registry.save_photo_look(photo.id, checksum, version, {}, failed=True)
            else:
                report.looked += 1
                if _is_preview(looked.look, photo):
                    report.previews += 1
                # What was asked now, and what the photo had already.
                embedding = looked.embedding or (
                    had.embedding if had is not None and _embedded(had) else None
                )
                horizon = looked.horizon or (
                    Horizon.from_dict(had.horizon) if had is not None and _measured(had) else None
                )
                vector = looked.vector or (had.vector if had is not None and _viewed(had) else None)
                report.without_embedding += embedding is None
                report.without_horizon += horizon is None
                report.without_vector += vector is None
                await registry.save_photo_look(
                    photo.id,
                    checksum,
                    version,
                    looked.look.to_dict(),
                    embedding=embedding,
                    embedding_model=CLIP.id if embedding is not None else None,
                    horizon=horizon.to_dict() if horizon is not None else None,
                    horizon_model=GEOCALIB.id if horizon is not None else None,
                    vector=vector,
                    vector_model=SIGLIP2.id if vector is not None else None,
                )
            done.add(photo.id)
            # Each look is kept at once: the work of a long pass is not lost if it stops.
            await registry.commit()
    return report


def plan_inputs(photos: Sequence[Asset], rows: Mapping[UUID, PhotoLookRow]) -> list[PlanPhoto]:
    """The photos of an album as the cut list needs them: those looked at, by this version and
    for their checksum, and readable. The embedding, how it is turned and the vector go along
    when they are of the current models."""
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
        vector = unpack_vector(row.vector) if _viewed(row) and row.vector is not None else None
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
                shot=shot_of(photo.original_file_name),
                vector=vector,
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
    return row.embedding is not None and row.embedding_model == CLIP.id


def _measured(row: PhotoLookRow) -> bool:
    return row.horizon_model == GEOCALIB.id and Horizon.from_dict(row.horizon) is not None


def _viewed(row: PhotoLookRow) -> bool:
    return row.vector is not None and row.vector_model == SIGLIP2.id


async def _missing(row: PhotoLookRow, clip: _Model, geocalib: _Model, siglip: _Model) -> LookModels:
    """The models a photo looked at lacks what of, among those there now."""
    return LookModels(
        clip=None if _embedded(row) else await clip.get(),
        geocalib=None if _measured(row) else await geocalib.get(),
        siglip=None if _viewed(row) else await siglip.get(),
    )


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


__all__ = [
    "LookModels",
    "Looked",
    "PhotoReport",
    "SlideshowContext",
    "artwork_frames",
    "look_at_photos",
    "plan_inputs",
]
