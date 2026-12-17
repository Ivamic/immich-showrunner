# SPDX-License-Identifier: AGPL-3.0-or-later
"""An album as a show: which videos are episodes, in which season, under which number and title."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Any
from uuid import UUID

from showrunner.config import PathMapping
from showrunner.immich.models import Album, Asset
from showrunner.model.naming import episode_file_stem, file_extension
from showrunner.model.paths import map_path

VISIBLE = frozenset({"timeline", "archive"})
SINGLE_SEASON = 1


class SeasonMode(StrEnum):
    YEAR = "year"  # a season per year of filming
    SINGLE = "single"  # the whole album is season 1


class SkipReason(StrEnum):
    NOT_A_VIDEO = "not_a_video"
    TRASHED = "trashed"
    OFFLINE = "offline"
    HIDDEN = "hidden"
    NO_PATH_MAPPING = "no_path_mapping"
    NO_EXTENSION = "no_extension"


@dataclass(frozen=True)
class Options:
    path_mappings: Sequence[PathMapping]
    show_prefix: str = ""
    person_prefix: str = ""
    title_max_length: int = 80
    # strftime format of the title of a video without a usable description.
    date_title_format: str = "%Y-%m-%d %H:%M"
    season_mode: SeasonMode = SeasonMode.YEAR


@dataclass(frozen=True)
class EpisodeEdit:
    """What the user changed on the page for one video; None leaves it to Immich."""

    title: str | None = None
    plot: str | None = None
    # Where the episode stands in the order of its season, instead of its time of filming.
    sort_at: datetime | None = None
    hidden: bool = False


@dataclass(frozen=True)
class ShowEdit:
    """What the user changed on the page for one album."""

    title: str | None = None


@dataclass(frozen=True)
class EpisodePerson:
    id: UUID
    name: str  # with the prefix


@dataclass(frozen=True)
class Episode:
    asset_id: UUID
    title: str
    plot: str
    filmed_at: datetime
    season: int
    number: int
    file_stem: str
    extension: str
    link_target: PurePosixPath
    people: tuple[EpisodePerson, ...] = ()
    # Changes when the preview of the video changes in Immich.
    picture_version: str = ""
    # The title and plot from Immich, before the edits of the user.
    auto_title: str = ""
    auto_plot: str = ""
    # Where it stands in the order of its season.
    sort_at: datetime | None = None
    original_file_name: str = ""
    # For artwork: the file of the video (changes only when it is replaced) and its length.
    checksum: str = ""
    duration_ms: int | None = None


@dataclass(frozen=True)
class Skipped:
    asset_id: UUID
    file_name: str
    reason: SkipReason


@dataclass(frozen=True)
class Special:
    """A slideshow of the photos of a year (or of a part of it), an episode of Season 0."""

    year: int
    part: int
    """1, 2… within the year; 0 when the year has one slideshow."""
    parts: int
    number: int
    """Its number in Season 0: the slideshows of the album in the order of their years."""
    title: str
    plot: str
    aired: date
    after_season: int | None
    """The season it is shown after (the year), when the show has it."""
    version: str
    """Of its cut list: the slideshow is drawn again when it changes."""
    clip: Any = field(compare=False, repr=False)
    """The cut list (`showrunner.slideshow.plan.Clip`), to draw it from."""
    style_id: str = ""
    """The style of the album: its title and credits are drawn in it."""
    waiting: str = ""
    """Why it is not drawn yet though planned (D-142): "photos" (some of its time are still to
    be looked at), "music" (the music is still to be looked at); empty when it may be drawn."""

    @property
    def key(self) -> str:
        return f"{self.year}-{self.part}"


@dataclass(frozen=True)
class Show:
    album_id: UUID
    title: str  # with the prefix
    sort_title: str
    plot: str
    episodes: tuple[Episode, ...]
    skipped: tuple[Skipped, ...] = field(default=())
    # The asset whose picture is the cover of the album, if it has one.
    cover_asset_id: UUID | None = None
    # Changes when the cover changes: another asset, or the same photo edited in Immich (D-114).
    cover_version: str = ""
    album_name: str = ""
    # Videos the user hid on the page.
    hidden: tuple[Episode, ...] = ()
    # Slideshows of the photos, in Season 0.
    specials: tuple[Special, ...] = ()
    season_mode: SeasonMode = SeasonMode.YEAR

    @property
    def seasons(self) -> tuple[int, ...]:
        return tuple(sorted({e.season for e in self.episodes}))


def split_description(description: str, max_length: int) -> tuple[str | None, str]:
    """The title and the plot of a video from its description in Immich.

    The first line is the title when it is not longer than `max_length`; the rest is the plot.
    Otherwise there is no title and the whole description is the plot."""
    text = description.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return None, ""
    first, _, rest = text.partition("\n")
    first = first.strip()
    if first and len(first) <= max_length:
        return first, rest.strip()
    return None, text


def skip_reason(asset: Asset) -> SkipReason | None:
    if asset.type != "VIDEO":
        return SkipReason.NOT_A_VIDEO
    if asset.is_trashed:
        return SkipReason.TRASHED
    if asset.is_offline:
        return SkipReason.OFFLINE
    if asset.visibility not in VISIBLE:
        return SkipReason.HIDDEN
    return None


def build_show(
    album: Album,
    assets: Iterable[Asset],
    options: Options,
    edits: Mapping[UUID, EpisodeEdit] | None = None,
    show_edit: ShowEdit | None = None,
    cover: Asset | None = None,
) -> Show:
    """Turn the videos of an album into the episodes of a show, in the order of filming, with
    the edits of the user on top. `cover`: the asset of the cover of the album when it is not one
    of `assets` (a photo), for the version of the poster."""
    edits = edits or {}
    skipped: list[Skipped] = []
    drafts: list[tuple[Asset, PurePosixPath, str]] = []
    seen: set[UUID] = set()
    for asset in assets:
        if asset.id in seen:
            continue
        seen.add(asset.id)
        if asset.id == album.album_thumbnail_asset_id:
            cover = asset
        reason = skip_reason(asset)
        target = None if reason else map_path(asset.original_path, options.path_mappings)
        extension = file_extension(asset.original_path)
        if reason is None and target is None:
            reason = SkipReason.NO_PATH_MAPPING
        if reason is None and not extension:
            reason = SkipReason.NO_EXTENSION
        if reason is not None or target is None:
            skipped.append(
                Skipped(asset.id, asset.original_file_name, reason or SkipReason.NO_PATH_MAPPING)
            )
            continue
        drafts.append((asset, target, extension))

    def season_of(asset: Asset) -> int:
        if options.season_mode is SeasonMode.YEAR:
            return asset.local_date_time.year
        return SINGLE_SEASON

    def sort_key(draft: tuple[Asset, PurePosixPath, str]) -> tuple[int, datetime, str]:
        asset = draft[0]
        edit = edits.get(asset.id)
        when = edit.sort_at if edit is not None and edit.sort_at is not None else None
        # The season comes from the time of filming; the order within it may be moved by hand.
        # The id breaks ties, so that the order is the same on every run.
        return (season_of(asset), _naive(when or asset.local_date_time), asset.id.hex)

    drafts.sort(key=sort_key)

    episodes: list[Episode] = []
    hidden: list[Episode] = []
    counters: dict[int, int] = {}
    for asset, target, extension in drafts:
        edit = edits.get(asset.id, EpisodeEdit())
        season = season_of(asset)
        auto_title, auto_plot = split_description(asset.description, options.title_max_length)
        if edit.title and auto_title:
            # The first line of the description is no longer the title: it goes back into the plot.
            auto_plot = f"{auto_title}\n{auto_plot}".strip()
        auto_title = auto_title or asset.local_date_time.strftime(options.date_title_format)
        number = 0 if edit.hidden else counters.get(season, 0) + 1
        episode = Episode(
            asset_id=asset.id,
            title=edit.title if edit.title else auto_title,
            plot=edit.plot if edit.plot is not None else auto_plot,
            filmed_at=asset.local_date_time,
            season=season,
            number=number,
            file_stem=episode_file_stem(asset.local_date_time, asset.original_file_name, asset.id),
            extension=extension,
            link_target=target,
            people=_people(asset, options.person_prefix),
            picture_version=asset.thumbhash or asset.updated_at.isoformat(),
            auto_title=auto_title,
            auto_plot=auto_plot,
            sort_at=edit.sort_at,
            original_file_name=asset.original_file_name,
            checksum=asset.checksum or asset.updated_at.isoformat(),
            duration_ms=asset.duration,
        )
        if edit.hidden:
            hidden.append(episode)
            continue
        counters[season] = number
        episodes.append(episode)

    album_name = album.album_name.strip() or "Untitled album"
    name = (show_edit.title if show_edit and show_edit.title else None) or album_name
    return Show(
        album_id=album.id,
        title=f"{options.show_prefix}{name}",
        sort_title=name,
        plot=album.description.strip(),
        episodes=tuple(episodes),
        skipped=tuple(skipped),
        cover_asset_id=album.album_thumbnail_asset_id,
        cover_version=cover_version(album.album_thumbnail_asset_id, cover),
        album_name=album_name,
        hidden=tuple(hidden),
        season_mode=options.season_mode,
    )


def cover_version(cover_id: UUID | None, cover: Asset | None) -> str:
    """The version of the poster taken from the cover of the album: the id of the asset, and for
    a photo edited in Immich (turned, cropped) also its thumbhash, which changes with each edit.
    A cover that was never edited keeps the version it had before edits were known."""
    if cover_id is None:
        return ""
    if cover is not None and cover.is_edited:
        return f"{cover_id}/{cover.thumbhash or 'edited'}"
    return str(cover_id)


def _naive(value: datetime) -> datetime:
    """Times of filming are local times written as UTC; compare them without the zone."""
    return value.replace(tzinfo=None)


def _people(asset: Asset, prefix: str) -> tuple[EpisodePerson, ...]:
    """People with a name, each once, in the order of Immich. A person without a name is someone
    the user of the key has not named, and does not go to the media server."""
    result: list[EpisodePerson] = []
    seen: set[UUID] = set()
    for person in asset.people:
        name = person.name.strip()
        if name and person.id not in seen:
            seen.add(person.id)
            result.append(EpisodePerson(person.id, f"{prefix}{name}"))
    return tuple(result)
