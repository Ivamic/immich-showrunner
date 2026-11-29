# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which pictures a show gets and what goes into each: the plan, before anything is drawn.

A job holds everything a picture is made of — the style and its version, the frames chosen
(by video and time), the text and the seed. Its version is a hash of that: the picture is drawn
again only when the hash changes, as a preview from Immich is downloaded again only when it
changes there."""

from __future__ import annotations

import hashlib
import json
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from showrunner.artwork.select import FrameLook, choose
from showrunner.artwork.style import OutputKind, Style
from showrunner.model.show import Show

RENDER_VERSION = 1
"""Raised when the renderer draws differently, so that every picture is made again."""
SHOW_OUTPUTS = (
    OutputKind.SERIES_POSTER,
    OutputKind.LANDSCAPE,
    OutputKind.FANART,
    OutputKind.LOGO,
)
FANART_SEED = 7919
"""The backdrop takes another choice of frames than the poster, so the two differ."""
PHOTO_AT = -1.0
"""The time of a "frame" that is a photo of the album, not a frame of a video: an album with
photos only is drawn from its photos (D-114)."""


@dataclass(frozen=True)
class ChosenFrame:
    asset_id: UUID
    at: float
    point: tuple[float, float]
    region: tuple[float, float, float, float] | None

    @classmethod
    def of(cls, look: FrameLook) -> ChosenFrame:
        return cls(UUID(look.asset_id), look.at, look.point, look.region)

    @property
    def photo(self) -> bool:
        """A photo of the album, read as a picture, not a frame of a video."""
        return self.at == PHOTO_AT


@dataclass(frozen=True)
class ArtworkJob:
    album_id: UUID
    kind: OutputKind
    season: int | None
    style_id: str
    style_version: int
    text: str
    seed: int
    frames: tuple[ChosenFrame, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "album_id": str(self.album_id),
            "kind": self.kind.value,
            "season": self.season,
            "style_id": self.style_id,
            "style_version": self.style_version,
            "text": self.text,
            "seed": self.seed,
            "frames": [
                {
                    "asset_id": str(f.asset_id),
                    "at": f.at,
                    "point": list(f.point),
                    "region": list(f.region) if f.region else None,
                }
                for f in self.frames
            ],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ArtworkJob:
        return cls(
            album_id=UUID(data["album_id"]),
            kind=OutputKind(data["kind"]),
            season=data["season"],
            style_id=data["style_id"],
            style_version=int(data["style_version"]),
            text=data["text"],
            seed=int(data["seed"]),
            frames=tuple(
                ChosenFrame(
                    asset_id=UUID(f["asset_id"]),
                    at=float(f["at"]),
                    point=(float(f["point"][0]), float(f["point"][1])),
                    region=(
                        (
                            float(f["region"][0]),
                            float(f["region"][1]),
                            float(f["region"][2]),
                            float(f["region"][3]),
                        )
                        if f["region"]
                        else None
                    ),
                )
                for f in data["frames"]
            ),
        )

    @property
    def version(self) -> str:
        data = [
            RENDER_VERSION,
            self.kind.value,
            self.season,
            self.style_id,
            self.style_version,
            self.text,
            self.seed,
            [
                [str(f.asset_id), round(f.at, 3), [round(v, 4) for v in f.point]]
                + ([[round(v, 4) for v in f.region]] if f.region else [])
                for f in self.frames
            ],
        ]
        digest = hashlib.sha256(json.dumps(data, ensure_ascii=False).encode()).hexdigest()
        return f"art-{digest[:32]}"


ArtworkKey = tuple[OutputKind, int | None]
ShowArtwork = Mapping[ArtworkKey, ArtworkJob]


def choose_style(album_id: UUID, style_ids: Sequence[str]) -> str:
    """A style for a new show: at random, but the same for the same album."""
    return random.Random(album_id.int).choice(sorted(style_ids))


def slot_key(kind: OutputKind, season: int | None) -> str:
    """The name of a picture of a show: `series_poster`, `fanart`, `season_poster:2024`…"""
    return kind.value if season is None else f"{kind.value}:{season}"


def parse_slot(key: str) -> ArtworkKey | None:
    kind, _, season = key.partition(":")
    try:
        output = OutputKind(kind)
    except ValueError:
        return None
    if season:
        return (output, int(season)) if season.isdigit() else None
    return (output, None) if output is not OutputKind.SEASON_POSTER else None


def plan_show(
    show: Show,
    looks: Mapping[UUID, Sequence[FrameLook]],
    style: Style,
    seed: int = 0,
    *,
    seeds: Mapping[str, int] | None = None,
    season_posters: bool = True,
    photos: Sequence[FrameLook] = (),
) -> dict[ArtworkKey, ArtworkJob]:
    """The pictures of a show. `looks` must cover its videos; a video without frames (one that
    could not be read) is left out. Without any frame of a video the pictures are drawn from
    `photos` (at `PHOTO_AT`), without posters of seasons; a show with neither gets no pictures.
    `seeds` gives a picture other frames than the rest (by its slot key)."""
    every = [look for episode in show.episodes for look in looks.get(episode.asset_id, ())]
    from_photos = not every
    if from_photos:
        every = list(photos)
    if not every:
        return {}
    limit = style.spec.max_frames
    title = show.sort_title
    own_seeds = seeds or {}
    jobs: dict[ArtworkKey, ArtworkJob] = {}

    def job(
        kind: OutputKind, season: int | None, text: str, pool: list[FrameLook], default: int
    ) -> None:
        picture_seed = own_seeds.get(slot_key(kind, season), default)
        chosen = choose(pool, limit, picture_seed) if pool else []
        jobs[(kind, season)] = ArtworkJob(
            album_id=show.album_id,
            kind=kind,
            season=season,
            style_id=style.id,
            style_version=style.spec.version,
            text=text,
            seed=picture_seed,
            frames=tuple(ChosenFrame.of(look) for look in chosen),
        )

    job(OutputKind.SERIES_POSTER, None, title, every, seed)
    job(OutputKind.LANDSCAPE, None, title, every, seed)
    job(OutputKind.FANART, None, "", every, seed + FANART_SEED)
    job(OutputKind.LOGO, None, title, [], seed)  # only the title
    if season_posters and not from_photos:
        for season in show.seasons:
            own = [
                look
                for episode in show.episodes
                if episode.season == season
                for look in looks.get(episode.asset_id, ())
            ]
            if own:
                job(OutputKind.SEASON_POSTER, season, str(season), own, seed)
    return jobs
