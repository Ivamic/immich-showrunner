# SPDX-License-Identifier: AGPL-3.0-or-later
"""One pass of the sync: read Immich once, then plan and carry the plan out for every target.

If Immich can not be read completely, the pass stops before anything is planned: an album that
could not be read must never look like an album without videos."""

import logging
from collections.abc import Awaitable, Callable, Collection, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path, PurePosixPath
from uuid import UUID

from showrunner.immich.client import (
    ImmichAuthError,
    ImmichClient,
    ImmichError,
    ImmichUnreachableError,
)
from showrunner.immich.models import Album, Asset
from showrunner.model.naming import show_folder_name
from showrunner.model.show import Options, SeasonMode, Show, Skipped, Special, build_show
from showrunner.progress import Step, step
from showrunner.schedule_hours import is_open, next_change
from showrunner.store.registry import Registry
from showrunner.sync.artwork import ArtworkContext, ArtworkError, ArtworkPlan, plan_artwork
from showrunner.sync.executor import (
    MARKER_NAME,
    Executor,
    Outcome,
    Result,
    UnsafePathError,
    empty_trash,
)
from showrunner.sync.plan import Action, ActionType, Entry, Plan, make_plan
from showrunner.sync.slideshow import (
    PhotoReport,
    SlideshowContext,
    artwork_frames,
    look_at_photos,
)
from showrunner.sync.specials import RenderError, SpecialsContext, plan_specials
from showrunner.targets.base import SLIDESHOWS, DesiredFile, FileKind, ImageSource, Target
from showrunner.targets.specials import SPECIALS_FOLDER

log = logging.getLogger(__name__)


@dataclass
class SyncReport:
    """What a pass did for one target. The counts of albums, the skipped videos and the people
    come from Immich and are the same for every target."""

    dry_run: bool
    target: str = ""
    plan: Plan = field(default_factory=Plan)
    albums: int = 0
    # Albums read from Immich in this pass; the others had not changed.
    albums_read: int = 0
    # The pass would remove most of the links and was not carried out.
    held: bool = False
    created: int = 0
    replaced: int = 0
    removed: int = 0
    # Videos of the albums that did not become episodes, with the name of the album.
    skipped: list[tuple[str, Skipped]] = field(default_factory=list)
    # Paths where something the app did not create was found and left alone.
    foreign: list[Outcome] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    # Folders of the shows whose files changed, for telling the media server.
    changed_folders: dict[UUID, str] = field(default_factory=dict)
    # Albums that are no longer visible and whose files were removed.
    gone_albums: frozenset[UUID] = field(default_factory=frozenset)
    # Albums the Immich user can see in this pass.
    visible_albums: frozenset[UUID] = field(default_factory=frozenset)
    # Shows the media server still has to be told about, after this pass.
    media_server_pending: int = 0
    # The media server did not answer at all (Kodi on a TV box that is off): not an error, the
    # shows wait for it.
    media_server_offline: bool = False
    # Pictures that could not be taken from Immich; they are tried again on the next pass.
    pictures_failed: list[str] = field(default_factory=list)
    # Videos still to look at for the pictures, per album.
    artwork_waiting: dict[UUID, int] = field(default_factory=dict)
    # Slideshows drawn in this pass, and those left for the next one (the time ran out or they
    # could not be drawn).
    slideshows_drawn: int = 0
    slideshows_waiting: int = 0
    slideshows_failed: list[str] = field(default_factory=list)
    # Pieces of music still to be looked at: no slideshow is drawn until they are (D-142).
    music_waiting: int = 0
    # Photos still to be looked at in the albums read, and the slideshows waiting for them or
    # for the music; when the next hours for drawing begin, if the slideshows wait for them.
    photos_waiting: int = 0
    slideshows_for_photos: int = 0
    slideshows_for_music: int = 0
    draws_from: datetime | None = None
    # Albums with work left after this pass (photos, pictures, slideshows): the next pass reads
    # them again even when it is a quick one and they did not change in Immich.
    unfinished_albums: frozenset[UUID] = field(default_factory=frozenset)
    # Albums whose slideshow was drawn again and replaced (in the folder of slideshows).
    renewed_albums: set[UUID] = field(default_factory=set)
    # People of the albums read in this pass: name as written for the media server -> Immich id.
    people: dict[str, UUID] = field(default_factory=dict)
    # Albums whose files could not all be written; their stamps are not moved on.
    failed_albums: set[UUID] = field(default_factory=set)
    # The output folder has lost the files the app wrote there (a disk that is not mounted, a
    # folder replaced): nothing was written to it.
    folder_missing: bool = False

    @property
    def ok(self) -> bool:
        return not self.held and not self.folder_missing and not self.errors


@dataclass(frozen=True)
class Output:
    """A target and where its files go. Without an executor nothing is written (a dry run).
    With `notify`, the shows whose files changed are queued for its media server."""

    target: Target
    executor: Executor | None
    notify: bool = False


@dataclass
class _Held:
    """What one output holds back until a slideshow is drawn: the planned actions on the drawn
    file and its NFO, and the links to it in the folder of slideshows with their NFOs (not planned
    yet: the file they point to is not there), with what the registry holds for those paths."""

    actions: list[Action] = field(default_factory=list)
    links: list[DesiredFile] = field(default_factory=list)
    entries: dict[PurePosixPath, Entry] = field(default_factory=dict)
    # Slideshows drawn before that the album no longer has: removed once it is drawn anew.
    removals: list[Action] = field(default_factory=list)

    def albums(self) -> set[UUID]:
        """Albums with a slideshow held back here."""
        return {a.album_id for a in self.actions} | {f.album_id for f in self.links}

    def versions(self) -> set[str]:
        return {_version(a.desired) for a in self.actions if _version(a.desired)} | {
            _version(f) for f in self.links if _version(f)
        }


SlideshowWritten = Callable[[frozenset[UUID]], Awaitable[None]]
"""Called after each slideshow is written and committed, with the albums visible in the pass:
to tell the media servers at once rather than at the end of the pass."""


@dataclass
class ImmichView:
    """What the albums of Immich should look like as shows, read once for all targets."""

    albums: int = 0
    visible: frozenset[UUID] = field(default_factory=frozenset)
    shows: list[tuple[Show, str]] = field(default_factory=list)
    untouched: set[UUID] = field(default_factory=set)
    hidden: set[UUID] = field(default_factory=set)
    folders: dict[UUID, str] = field(default_factory=dict)
    read: list[Album] = field(default_factory=list)
    changed: set[UUID] = field(default_factory=set)
    """Albums read that changed in Immich since they were last written (or are new)."""
    skipped: list[tuple[str, Skipped]] = field(default_factory=list)
    people: dict[str, UUID] = field(default_factory=dict)
    artwork: ArtworkPlan = field(default_factory=ArtworkPlan)
    photos: PhotoReport = field(default_factory=PhotoReport)


async def read_immich(
    immich: ImmichClient,
    registry: Registry,
    options: Options,
    *,
    full: bool,
    record_shows: bool,
    again: Collection[UUID] = (),
) -> ImmichView:
    """Read the albums and build their shows. A quick pass (`full=False`) leaves alone the albums
    that have not changed since their files were last written, but for those in `again`: work
    on them was left for later (photos to look at, slideshows to draw). With `record_shows`, a
    new album gets its row (and so its folder name) in the registry."""
    view = ImmichView()
    albums = await immich.albums()
    rows = await registry.shows()
    view.albums = len(albums)
    view.visible = frozenset(album.id for album in albums)
    for index, album in enumerate(albums):
        row = rows.get(album.id)
        if (
            row is not None
            and not full
            and album.id not in again
            and _unchanged(album, row.album_updated_at, row.assets_modified_at)
        ):
            view.untouched.add(album.id)
            view.folders[album.id] = row.folder_name
            continue
        if row is None or not _unchanged(album, row.album_updated_at, row.assets_modified_at):
            view.changed.add(album.id)
        if row is None and record_shows:
            row = await registry.add_show(album.id, album.album_name)
        folder = (
            row.folder_name if row is not None else show_folder_name(album.album_name, album.id)
        )
        view.folders[album.id] = folder
        view.read.append(album)
        step(Step.IMMICH, index, len(albums), album.album_name)
        if row is not None and row.hidden:
            # Hidden on the page: no files, as if the album were not shared.
            view.hidden.add(album.id)
            continue
        mode = SeasonMode(row.season_mode) if row is not None else options.season_mode
        videos = [video async for video in immich.album_videos(album.id)]
        show = build_show(
            album,
            videos,
            replace(options, season_mode=mode),
            await registry.episode_edits(album.id) if row is not None else {},
            Registry.show_edit(row) if row is not None else None,
            cover=await _cover(immich, album, videos),
        )
        view.skipped.extend((album.album_name, item) for item in show.skipped)
        for episode in show.episodes:
            view.people.update((person.name, person.id) for person in episode.people)
        view.shows.append((show, folder))
    return view


async def apply_output(
    view: ImmichView,
    output: Output,
    *,
    immich: ImmichClient,
    registry: Registry,
    force: bool = False,
    pictures: dict[ImageSource, bytes] | None = None,
    artwork: ArtworkContext | None = None,
    ready_slideshows: frozenset[PurePosixPath] | None = None,
    renewed: frozenset[UUID] = frozenset(),
    held: _Held | None = None,
    drawing: Collection[UUID] = (),
) -> SyncReport:
    """Bring the output folder of one target in line with `view`, all but the slideshows still to
    be drawn: those wait in `held` (see `_write_drawn`). Nothing is committed here. `pictures`
    keeps what was downloaded or drawn for one target, so that another takes it from there.
    The slideshows of an album with one still to draw, here or in `drawing` (held by the folder
    of slideshows), are not removed: those drawn before stay until the album is drawn anew."""
    held = _Held() if held is None else held
    name = output.target.name
    step(Step.FILES, detail=name)
    report = SyncReport(
        dry_run=output.executor is None,
        target=name,
        albums=view.albums,
        albums_read=len(view.read),
        skipped=list(view.skipped),
        visible_albums=view.visible,
        people=dict(view.people),
        artwork_waiting=dict(view.artwork.waiting),
    )
    desired: list[DesiredFile] = []
    for show, folder in view.shows:
        desired.extend(output.target.files(show, folder, view.artwork.shows.get(show.album_id)))
    if ready_slideshows is not None:
        desired, held.links = _linked_when_drawn(desired, ready_slideshows)
    recorded = await registry.entries(name)
    waiting = {file.path for file in held.links}
    held.entries = {entry.path: entry for entry in recorded if entry.path in waiting}
    plan = make_plan(
        desired,
        recorded,
        untouched_albums=view.untouched,
        removed_on_purpose=view.hidden,
    )
    report.plan = plan
    report.changed_folders = {
        album_id: view.folders[album_id]
        for album_id in plan.changed_albums
        if album_id in view.folders
    }
    report.gone_albums = frozenset(plan.changed_albums - view.folders.keys())
    if plan.is_mass_removal and not force:
        report.held = True
        log.error(
            "%s: the sync would remove %d of %d links and was not carried out",
            name,
            plan.links_removed,
            plan.links_before,
        )
        return report
    executor = output.executor
    if executor is None:
        return report
    if recorded and not executor.has_marker():
        # The app wrote here before, and its marker is gone: most likely the disk is not mounted
        # and this is the empty folder under it. Writing now would put files on another disk, and
        # the media server would take every show for removed.
        report.folder_missing = True
        report.changed_folders, report.gone_albums = {}, frozenset()
        message = (
            f"{name}: the output folder has lost its {MARKER_NAME} file: is the disk mounted? "
            "Nothing was written there"
        )
        report.errors.append(message)
        log.error("%s", message)
        return report

    cache = {} if pictures is None else pictures
    actions = await _with_pictures(immich, plan.actions, report, cache, artwork)
    actions, held.actions = _hold_videos(actions)
    kept = set(drawing) | held.albums()
    held.removals = [a for a in actions if _slideshow_removal(a) and a.album_id in kept]
    actions = [a for a in actions if a not in held.removals]
    executor.ensure_marker()
    for action in actions:
        await _apply(executor, action, report, registry, name)
    # A slideshow drawn again in the folder of slideshows: the link here did not change, the
    # show did.
    others = {a for a in renewed if a in view.folders and a not in plan.changed_albums}
    report.changed_folders.update({a: view.folders[a] for a in others})
    if output.notify:
        await registry.mark_pending(plan.changed_albums | others, name)
    return report


async def finish_pass(
    view: ImmichView, registry: Registry, reports: Sequence[SyncReport]
) -> frozenset[UUID]:
    """Remember the people and how the albums looked, then commit everything the targets wrote.
    When a target held a mass removal or could not reach its folder, no album is stamped: the next
    quick pass must look at them all again. Returns the albums read with work left: an album not
    stamped keeps the stamp of before, which may still match Immich, so the next quick pass is
    told to read it all the same."""
    await registry.remember_people(view.people)
    unfinished = {album.id for album in view.read}
    if not any(report.held or report.folder_missing for report in reports):
        failed = set().union(*(report.failed_albums for report in reports))
        # Shows with videos still to look at for their pictures are read again next time.
        failed |= view.artwork.incomplete
        failed |= view.photos.incomplete
        for album in view.read:
            if album.id not in failed:
                await registry.set_stamps(
                    album.id, album.updated_at, album.last_modified_asset_timestamp
                )
        await registry.settle_prompts([a.id for a in view.read if a.id not in failed])
        unfinished &= failed
    await registry.commit()
    return frozenset(unfinished)


async def sync_outputs(
    *,
    immich: ImmichClient,
    registry: Registry,
    outputs: Sequence[Output],
    options: Options,
    full: bool = True,
    force: bool = False,
    artwork: ArtworkContext | None = None,
    slideshow: SlideshowContext | None = None,
    specials: SpecialsContext | None = None,
    on_slideshow: SlideshowWritten | None = None,
    again: Collection[UUID] = (),
) -> list[SyncReport]:
    """One pass for every output. A dry run (no output has an executor) writes nothing, neither
    to the disks nor to the database. With `artwork`, the shows get pictures drawn from the
    frames of their videos. With `slideshow`, the photos of the albums read are looked at.

    Everything else is written first; then the slideshows are drawn one by one, and each is
    written to every output, committed and handed to `on_slideshow` as soon as it is drawn: a
    slideshow does not wait for the others of the pass. `again`: albums a quick pass reads
    though they did not change (see `finish_pass`)."""
    writes = any(output.executor is not None for output in outputs)
    view = await read_immich(immich, registry, options, full=full, record_shows=writes, again=again)
    if slideshow is not None and writes:
        albums = [album for album in view.read if album.id not in view.hidden]
        view.photos = await look_at_photos(immich, albums, registry, slideshow)
        if view.photos.looked or view.photos.unreadable:
            log.info(
                "slideshows: looked at %d photos (%d could not be read); %d albums wait for more",
                view.photos.looked,
                view.photos.unreadable,
                len(view.photos.waiting),
            )
        if view.photos.without_embedding:
            log.info(
                "slideshows: %d photos have no embedding yet, the model is not there",
                view.photos.without_embedding,
            )
        if view.photos.without_horizon:
            log.info(
                "slideshows: %d photos are not measured for their horizon yet, the model is not "
                "there",
                view.photos.without_horizon,
            )
        if view.photos.without_vector:
            log.info(
                "slideshows: %d photos have no SigLIP 2 vector yet, the model is not there",
                view.photos.without_vector,
            )
        if view.photos.previews and slideshow.full:
            log.warning(
                "slideshows: %d photos came as previews of Immich, not in full size; turn on "
                "full-size images in the image settings of Immich for HEIC and RAW photos",
                view.photos.previews,
            )
    if artwork is not None and writes:
        # After the photos are looked at: an album of photos only is drawn from its photos.
        frames = {
            album: artwork_frames(assets, await registry.photo_looks([a.id for a in assets]))
            for album, assets in view.photos.photos.items()
            if assets
        }
        view.artwork = await plan_artwork(view.shows, registry, artwork, frames)
        if view.artwork.looked or view.artwork.unreadable:
            log.info(
                "artwork: looked at %d videos (%d could not be read); %d shows wait for more",
                view.artwork.looked,
                view.artwork.unreadable,
                len(view.artwork.waiting),
            )
    if slideshow is not None and specials is not None and writes:
        view.shows = await plan_specials(view.shows, view.photos, registry, specials)
    if writes:
        # What was read and planned is kept before anything is drawn: drawing takes long, and
        # rows held until the end would keep the page waiting when it saves a choice. The
        # albums are stamped only at the end, so a pass that stops is read again.
        await registry.commit()
    pictures: dict[ImageSource, bytes] = {}
    # The folder of slideshows first: the output folders link only to slideshows that are there,
    # and a slideshow replaced there makes its show changed for the media servers (D-102).
    ready: frozenset[PurePosixPath] | None = None
    renewed: set[UUID] = set()
    reports = []
    ordered = sorted(outputs, key=lambda o: o.target.name != SLIDESHOWS)
    helds = [_Held() for _ in ordered]
    drawing: set[UUID] = set()
    for output, held in zip(ordered, helds, strict=True):
        report = await apply_output(
            view,
            output,
            immich=immich,
            registry=registry,
            force=force,
            pictures=pictures,
            artwork=artwork,
            ready_slideshows=ready,
            renewed=frozenset(renewed),
            held=held,
            drawing=frozenset(drawing),
        )
        drawing |= held.albums()
        reports.append(report)
        if output.target.name == SLIDESHOWS:
            ready = frozenset(e.path for e in await registry.entries(SLIDESHOWS))
            renewed |= report.renewed_albums
    for report in reports:
        report.photos_waiting = view.photos.left
        if specials is not None:
            report.music_waiting = specials.music_waiting
    if writes:
        await _draw_held(
            immich,
            registry,
            view,
            list(zip(ordered, reports, helds, strict=True)),
            specials,
            on_slideshow,
        )
    if specials is not None:
        specials.clean()
    for output in outputs:
        executor = output.executor
        if executor is not None and executor.trash is not None:
            emptied = empty_trash(executor.trash, executor.trash_days)
            if emptied:
                log.info("slideshows: %d old ones left the trash", emptied)
    if writes:
        unfinished = await finish_pass(view, registry, reports)
        for report in reports:
            report.unfinished_albums = unfinished
    return reports


async def run_sync(
    *,
    immich: ImmichClient,
    registry: Registry,
    executor: Executor | None,
    target: Target,
    options: Options,
    full: bool = True,
    force: bool = False,
    notify_media_server: bool = False,
) -> SyncReport:
    """One pass for a single target; see `sync_outputs`."""
    (report,) = await sync_outputs(
        immich=immich,
        registry=registry,
        outputs=[Output(target, executor, notify_media_server)],
        options=options,
        full=full,
        force=force,
    )
    return report


async def _with_pictures(
    immich: ImmichClient,
    actions: tuple[Action, ...],
    report: SyncReport,
    pictures: dict[ImageSource, bytes],
    artwork: ArtworkContext | None = None,
) -> list[Action]:
    """Download or draw the pictures that have to be written, before anything is written.

    A picture Immich can not give is left out of this pass and noted; it is tried again on the
    next one. When Immich does not answer at all, the pass stops here, before any change."""
    result: list[Action] = []
    for action in actions:
        desired = action.desired
        if desired is None or desired.image is None or action.type is ActionType.REMOVE:
            result.append(action)
            continue
        content = pictures.get(desired.image)
        if content is None and desired.image.artwork is not None:
            if artwork is None:
                continue
            try:
                content = await artwork.draw(desired.image.artwork)
            except ArtworkError as exc:
                report.pictures_failed.append(f"{action.path}: {exc}")
                report.failed_albums.add(action.album_id)
                log.warning("picture %s not drawn: %s", action.path, exc)
                continue
            pictures[desired.image] = content
        if content is None:
            try:
                if desired.image.of_person:
                    content = await immich.person_picture(desired.image.asset_id)
                else:
                    content = await immich.preview(desired.image.asset_id)
            except (ImmichUnreachableError, ImmichAuthError):
                raise
            except ImmichError as exc:
                report.pictures_failed.append(f"{action.path}: {exc}")
                log.warning("picture %s not taken from Immich: %s", action.path, exc)
                continue
            pictures[desired.image] = content
        result.append(replace(action, desired=replace(desired, content=content)))
    return result


def _linked_when_drawn(
    desired: list[DesiredFile], ready: frozenset[PurePosixPath]
) -> tuple[list[DesiredFile], list[DesiredFile]]:
    """The files to plan now, and those held back: a link to a slideshow that is not in the
    folder of slideshows yet, and its NFO, wait until it is drawn (later in the pass, or in a
    later one)."""
    waiting: set[PurePosixPath] = set()
    for file in desired:
        if file.video is None or file.kind is not FileKind.LINK or file.link_target is None:
            continue
        if PurePosixPath(*file.link_target.parts[-2:]) not in ready:
            waiting.add(file.path)
    held = waiting | {path.with_suffix(".nfo") for path in waiting}
    return (
        [file for file in desired if file.path not in held],
        [file for file in desired if file.path in held],
    )


def _hold_videos(actions: Sequence[Action]) -> tuple[list[Action], list[Action]]:
    """The actions to carry out now, and those held until their slideshow is drawn: the writing
    of a slideshow and of its NFO. Removals are never held."""
    videos = {
        a.path
        for a in actions
        if a.kind is FileKind.VIDEO and a.type is not ActionType.REMOVE and a.desired is not None
    }
    held = videos | {path.with_suffix(".nfo") for path in videos}
    now = [a for a in actions if a.path not in held or a.type is ActionType.REMOVE]
    later = [a for a in actions if a.path in held and a.type is not ActionType.REMOVE]
    return now, later


def _slideshow_removal(action: Action) -> bool:
    """The removal of a slideshow, of a link to one or of its NFO."""
    if action.type is not ActionType.REMOVE:
        return False
    if action.kind is FileKind.VIDEO:
        return True
    return action.path.parent.name == SPECIALS_FOLDER and action.kind in (
        FileKind.LINK,
        FileKind.EPISODE_NFO,
    )


def _version(file: DesiredFile | None) -> str:
    return file.video.version if file is not None and file.video is not None else ""


async def _apply(
    executor: Executor, action: Action, report: SyncReport, registry: Registry, name: str
) -> Outcome | None:
    """Carry out one action and record what it did; None when it failed (noted in the report)."""
    try:
        outcome = executor.apply(action)
    except (UnsafePathError, OSError) as exc:
        report.failed_albums.add(action.album_id)
        report.errors.append(f"{name}: {action.type.value} {action.path}: {exc}")
        log.error("%s: %s %s failed: %s", name, action.type.value, action.path, exc)
        return None
    if outcome.result is Result.FOREIGN:
        report.foreign.append(outcome)
        log.warning("%s: %s: %s; left alone", name, action.path, outcome.detail)
    if outcome.forget:
        await registry.forget(action.path, name)
    elif outcome.record and action.desired is not None:
        await registry.record(action.desired, name)
    if outcome.result is Result.DONE:
        if action.type is ActionType.CREATE:
            report.created += 1
        elif action.type is ActionType.REPLACE:
            report.replaced += 1
            if action.kind is FileKind.VIDEO:
                report.renewed_albums.add(action.album_id)
        else:
            report.removed += 1
    return outcome


async def _draw_held(
    immich: ImmichClient,
    registry: Registry,
    view: "ImmichView",
    outputs: list[tuple[Output, SyncReport, _Held]],
    specials: SpecialsContext | None,
    on_slideshow: SlideshowWritten | None,
) -> None:
    """Draw the slideshows the outputs hold back, as long as the time of the pass allows, and
    write each to every output as soon as it is drawn (the folder of slideshows first, then the
    links to it). Those not there yet first, then those drawn again for what changed in their
    album (in Immich or on the page), then those drawn again only for new rules; in each, the
    newest years first and the parts of a year in their order (D-142). One that waits for its
    photos or the music, or is not drawn in time, is left for the next pass with its NFO, and
    its album is not stamped; the slideshow drawn before stays meanwhile (D-101)."""
    prompt = {a for a, c in (await registry.album_slideshows()).items() if c.prompt}
    wanted: dict[str, tuple[Special, UUID]] = {}
    rank: dict[str, int] = {}
    for _, _, held in outputs:
        for action in held.actions:
            desired = action.desired
            if action.kind is FileKind.VIDEO and desired is not None and desired.video is not None:
                version = desired.video.version
                wanted.setdefault(version, (desired.video.special, desired.album_id))
                album = desired.album_id
                level = (
                    0
                    if action.type is ActionType.CREATE
                    else 1
                    if album in view.changed or album in prompt
                    else 2
                )
                rank[version] = min(rank.get(version, level), level)
    order = sorted(
        (pair for pair in wanted.values() if not pair[0].waiting),
        key=lambda pair: (rank[pair[0].version], -pair[0].year, pair[0].part),
    )
    for _, report, _ in outputs:
        report.slideshows_for_photos = sum(1 for s, _ in wanted.values() if s.waiting == "photos")
        report.slideshows_for_music = sum(1 for s, _ in wanted.values() if s.waiting == "music")
        if specials is not None and order and not is_open(specials.schedule, specials.now()):
            report.draws_from = next_change(specials.schedule, specials.now())
    for position, (special, album_id) in enumerate(order):
        if specials is None or not (specials.drawn(special.version) or specials.may_begin()):
            continue
        step(Step.DRAW, position, len(order), f"{special.clip.title} · {special.title}")
        try:
            path, digest = await specials.draw(
                immich, special, album_id, queue=len(order) - position - 1
            )
        except (RenderError, ImmichError, OSError) as exc:
            for _, report, held in outputs:
                for action in held.actions:
                    if (
                        action.kind is FileKind.VIDEO
                        and _version(action.desired) == special.version
                    ):
                        report.slideshows_failed.append(f"{action.path}: {exc}")
            log.warning("slideshow %s of album %s not drawn: %s", special.title, album_id, exc)
            continue
        renewed = False
        for output, report, held in outputs:
            renewed |= await _write_drawn(
                output, report, held, registry, view, special, album_id, (path, digest), renewed
            )
        await registry.commit()
        if on_slideshow is not None:
            await on_slideshow(view.visible)
    # The slideshows an album no longer has go once all of its new ones are written.
    drawing = set().union(*(held.albums() for _, _, held in outputs))
    for output, report, held in outputs:
        if output.executor is None:
            continue
        for action in held.removals:
            if action.album_id not in drawing:
                await _apply(output.executor, action, report, registry, output.target.name)
        if held.removals:
            await registry.commit()
    for _, report, held in outputs:
        report.slideshows_waiting += sum(1 for a in held.actions if a.kind is FileKind.VIDEO)
        report.failed_albums |= {a.album_id for a in held.actions}
        report.failed_albums |= {f.album_id for f in held.links}


async def _write_drawn(
    output: Output,
    report: SyncReport,
    held: _Held,
    registry: Registry,
    view: "ImmichView",
    special: Special,
    album_id: UUID,
    drawn: tuple[Path, str],
    renewed: bool,
) -> bool:
    """Write one drawn slideshow to one output: the file (or the link to it in the folder of
    slideshows, which was written first) and its NFO. Returns whether it replaced a slideshow
    drawn before (in the folder of slideshows: the links stay, the shows changed)."""
    executor = output.executor
    if executor is None:
        return False
    name = output.target.name
    version = special.version
    if version not in held.versions():
        if renewed and output.notify and album_id in view.folders:
            # Drawn again in the folder of slideshows: the link here is the same, the show not.
            await registry.mark_pending({album_id}, name)
            report.changed_folders[album_id] = view.folders[album_id]
        return False
    videos = {
        a.path for a in held.actions if a.kind is FileKind.VIDEO and _version(a.desired) == version
    }
    mine = {*videos, *(p.with_suffix(".nfo") for p in videos)}
    actions = [a for a in held.actions if a.path in mine]
    links = {f.path for f in held.links if f.kind is FileKind.LINK and _version(f) == version}
    if links:
        ready = {e.path for e in await registry.entries(SLIDESHOWS)}
        links = {
            f.path
            for f in held.links
            if f.path in links
            and f.link_target is not None
            and PurePosixPath(*f.link_target.parts[-2:]) in ready
        }
    linked = {*links, *(p.with_suffix(".nfo") for p in links)}
    files = [f for f in held.links if f.path in linked]
    entries = [held.entries[f.path] for f in files if f.path in held.entries]
    actions += make_plan(files, entries).actions
    held.actions = [a for a in held.actions if a.path not in mine]
    held.links = [f for f in held.links if f.path not in linked]
    replaced = False
    albums: set[UUID] = set()
    for action in actions:
        if action.kind is FileKind.VIDEO and action.desired is not None:
            action = replace(
                action, desired=replace(action.desired, drawn=drawn[0], drawn_hash=drawn[1])
            )
        outcome = await _apply(executor, action, report, registry, name)
        if outcome is None:
            continue
        albums.add(action.album_id)
        if action.kind is FileKind.VIDEO and outcome.result is Result.DONE:
            report.slideshows_drawn += 1
            replaced |= action.type is ActionType.REPLACE
    if output.notify and albums:
        await registry.mark_pending(albums, name)
        report.changed_folders.update({a: view.folders[a] for a in albums if a in view.folders})
    return replaced


async def _cover(immich: ImmichClient, album: Album, videos: list[Asset]) -> Asset | None:
    """The asset of the cover of the album, for the version of the poster: one of its videos, or
    else asked of Immich (a photo, which may have been edited there). None when Immich does not
    give it: the poster then keeps the version by the id of the asset."""
    cover_id = album.album_thumbnail_asset_id
    if cover_id is None:
        return None
    found = next((video for video in videos if video.id == cover_id), None)
    if found is not None:
        return found
    try:
        return await immich.asset(cover_id)
    except (ImmichUnreachableError, ImmichAuthError):
        raise
    except ImmichError as exc:
        log.info("the cover %s of album %s was not read: %s", cover_id, album.id, exc)
        return None


def _unchanged(album: Album, updated_at: object, assets_modified_at: object) -> bool:
    return (
        updated_at is not None
        and album.updated_at == updated_at
        and album.last_modified_asset_timestamp == assets_modified_at
    )
