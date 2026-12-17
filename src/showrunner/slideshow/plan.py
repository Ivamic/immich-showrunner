# SPDX-License-Identifier: AGPL-3.0-or-later
"""The cut list of a slideshow: which photos, in what order, for how long, how the camera moves
over each and how one gives way to the next. Pure logic and deterministic: the same photos give
the same list, and the version of a list (a hash of it) says when a slideshow is to be made again.

The rules (see D-091, D-097, D-106, D-107, D-108):

- a season (a year, or the whole album when it is one season) is a slideshow for each 150 photos
  left after near copies and junk (D-131), each a stretch of its time with about as many photos,
  cut between days where it can be and else at the longest pauses and moves of a day;
- a slideshow is one piece of music (D-126): its photos as many as the piece holds, at about four
  seconds each, so that the last photo and the credits end with the piece; a stretch with fewer
  photos takes a shorter piece, or the shortest, ended early at a phrase (D-130);
- the order is the time of taking; a scene ends with the day, after a pause of more than two
  hours or a move of more than about 20 km; within a scene a photo may move a place or two so
  that standing and lying photos change less often, and a picture far apart in its light is not
  followed by one like the picture before it (D-139);
- screenshots, documents and receipts are left out; a series of near copies becomes its best
  photo; when more photos are left than the piece holds, each day gives a share by the square
  root of its photos (a day of a few gives them all), chosen by their worth and their places
  (D-136);
- about four seconds a photo (six in an album mostly without people, D-141), longer for groups
  and panoramas, shorter in a busy scene;
- the camera moves slowly towards the faces (or what draws the eye), zooming in and out in turn;
  a standing photo is shown whole over a blurred copy of itself, a panorama is travelled along
  a part of it, around what draws the eye, from left to right (D-139);
- a dissolve within a scene, longer between photos alike, short between photos of another shape
  or far apart in their light (D-139); a fade through black between scenes."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timedelta
from enum import StrEnum
from itertools import pairwise
from typing import Any, Protocol
from uuid import UUID

import numpy as np

from showrunner.artwork.select import likeness
from showrunner.model.naming import WHOLE_ALBUM
from showrunner.slideshow.content import is_junk, shares
from showrunner.slideshow.embed import similarity
from showrunner.slideshow.horizon import Horizon, angle, kept, level_box, level_point
from showrunner.slideshow.photos import PhotoLook, distance
from showrunner.slideshow.quality import score as worth_of
from showrunner.slideshow.words import DEFAULT_LANGUAGE, months

PLAN_VERSION = 8
"""Raised when the rules change, so that every slideshow is made again (2: a series is measured
against its first photo, not the one before; 3: a share for each day, parts of whole days; 4: a
milder likeness within a minute, never junk with a face, photos of a scene unlike each other;
5: twenty minutes a season, shared among its days; a busy day may be cut at its pauses; 6: the
date on a line of its own under the title, a part named by its months; 7: a slideshow for each
150 photos, one piece of music each, its photos as many as the piece holds; 8: photos of a
scene regrouped by their shape and light, short dissolves between shapes, a part of a panorama,
copies under another date, a calm pace, every photo shown or an order by meaning on request)."""
ASPECT = 16 / 9

SCENE_GAP = timedelta(hours=2)
SCENE_DISTANCE_KM = 20.0
SERIES_WINDOW = timedelta(minutes=15)
SERIES_GAP = timedelta(minutes=2)
SERIES_SIMILARITY = 0.92
"""A photo this alike to the first of a series, taken at most SERIES_GAP after the one before and
within SERIES_WINDOW of the first, belongs to it: only the best of a series stays."""
SERIES_CLOSE = timedelta(minutes=1)
SERIES_CLOSE_SIMILARITY = 0.85
"""Within SERIES_CLOSE of the first of a series, a milder likeness is enough: a step closer or
another pose of the same moment (a crop of 65-85 % of a photo stays at 0.85 or above, D-107)."""
DIVERSE = 0.88
"""Photos of a scene this alike to one already chosen come only when nothing else is left."""
SERIES_VECTOR_SIMILARITY = 0.94
TWIN_GAP = timedelta(seconds=5)
TWIN_VECTOR_SIMILARITY = 0.88
"""With SigLIP 2 vectors (D-135): a photo this alike to the first of a series belongs to it (in
the same window and gap as above); taken at most TWIN_GAP after the one before, a milder
likeness is enough. Chosen on a person's answers about neighbours in time: 41 of 42 pairs at
0.94 or more were "the same", half of those below."""
VERSION_SIMILARITY = 0.7
"""Photos of one shot (the same number of file, taken at the same time: RAW and JPEG, an edit, a
crop, a stitched panorama) are one photo when at least this alike: two cameras that gave the same
number in the same second are not one (D-135)."""
EDIT_SIMILARITY = 0.9
"""Files of one number taken at another time (an edit saved with the date of the edit, a copy
with another time zone) are one shot when at least this alike: the time no longer vouches for
them (D-140). A number that is a date (IMG_20190708_173320) is not the number of a shot."""
PLACE_SIMILARITY = 0.8
"""Photos of a day this alike on average (SigLIP 2) are one place or theme: a beach, a street, a
church (D-136)."""
PLACE_PENALTY = 1.0
LIKE_FROM = 0.8
LIKE_PENALTY = 6.0
"""What choosing a photo costs, in the units of its worth (one spread of the album): for each
photo of its place already chosen, and for its likeness to the photo chosen that it is most
alike, from LIKE_FROM up (the whole of LIKE_PENALTY at 1). Ten photos of a beach give one or two,
the rest of the day goes to other places; at a party, where all is alike, the order of time
stays (D-136)."""
FACE_WORTH = 0.3
"""A little more worth for a photo with people in it."""
SERIES_HASH_BITS = 10
SERIES_LIKENESS = 0.9
"""Without embeddings: hashes this close and colours this alike make a series."""
CLIP_PHOTOS = 150
"""A slideshow for each this many photos of a season left after near copies and junk (D-131):
the rest of them are not shown."""
NO_MUSIC_SECONDS = 240.0
"""How long a slideshow is without music."""
CUT_IN_DAY = 30.0**2
CUT_IN_SCENE = 45.0**2
"""What a cut costs, in the squared photos parts are balanced by: between days nothing; within a
day as much as a part 30 photos off its share, within a scene 45: a day is cut only when whole
days would make parts much too unequal."""
MOVE_MINUTES_PER_KM = 30.0
"""Where to cut a scene: its longest pause, a kilometre moved counting as half an hour."""
POOR = 0.2
MIN_PHOTOS = 6
"""A year with fewer photos gets no slideshow."""

PHOTO_SECONDS = 4.0
CALM_SECONDS = 6.0
CALM_SHARE = 0.7
"""An album with this share of its photos or more without a face (landscapes, nature) is shown
at a calm pace: about CALM_SECONDS a photo instead of PHOTO_SECONDS (D-141)."""
MIN_SECONDS, MAX_SECONDS = 3.0, 5.0
BUSY_SCENE = 8
TITLE_SECONDS = 3.5
CREDITS_SECONDS = 4.0
FILL = (0.8, 1.25)
"""The photos of a slideshow are made longer or shorter, all alike, to fill their piece of music
when this much does it; else the piece ends early, at a phrase."""

ZOOM = 1.12
MIN_ZOOM = 1.04
"""Less than this does not look like a move: the camera glides instead."""
GLIDE = 0.12
"""How far a gliding camera travels, as a share of its frame."""
STANDING_ZOOM = 1.06
STANDING = 1.25
"""Photos narrower than this (width / height) are shown whole over a blurred copy."""
PANORAMA = 2.2
PAN_TRAVEL = 0.35
"""How far the camera travels along a panorama, as a share of its frame: a part of it, slowly,
not the whole of it (D-139)."""

DISSOLVE_MIN, DISSOLVE_MAX = 0.6, 1.4
FADE_BLACK_SECONDS = 1.0
FAR_APART = 0.55
"""Pictures this far apart in their light and colour (`apart`) are not dissolved into each other
for long: the dissolve looks muddy. Measured on albums: alike pictures 0.1, a usual pair 0.3 to
0.4, far apart 0.6 and more."""
CONTRAST = 0.4
"""A join between pictures this far apart in their light (`apart`) is a jolt to the eye:
`_regroup` avoids it where it can, at half the cost of a change of shape (D-141)."""
CLOSE = 0.04
CLOSE_RUN = 3
"""A photo whose faces cover this share of it is a close shot; in an order by meaning no more
than CLOSE_RUN of them follow one another: the eye tires (D-141)."""
TIME, MEANING = "time", "meaning"
"""The order of the photos of a slideshow: the time of taking, or each next to the one most like
it in meaning (an album with no story in time: nature, the best shots of the years; D-141)."""
REACH = 2
"""How many places a photo may move from its time within its scene (`_regroup`)."""


class Layout(StrEnum):
    FILL = "fill"
    """The photo fills the frame; the camera moves over a part of it."""
    BLURRED = "blurred"
    """The whole photo over a blurred, enlarged copy of itself."""
    PAN = "pan"
    """A panorama, travelled from one end to the other."""


class Transition(StrEnum):
    CUT = "cut"
    DISSOLVE = "dissolve"
    FADE_BLACK = "fadeblack"


Rect = tuple[float, float, float, float]
"""x, y, width, height as shares of the photo."""


@dataclass(frozen=True)
class PlanPhoto:
    """A photo as the plan needs it: when and where it was taken, its look and embedding."""

    asset_id: UUID
    taken: datetime
    look: PhotoLook
    latitude: float | None = None
    longitude: float | None = None
    embedding: np.ndarray | None = field(default=None, compare=False, repr=False)
    edit: str = ""
    """The edit of the photo in Immich (turned, cropped), when it has one: the edited picture is
    shown, and another edit makes the slideshow again."""
    city: str = ""
    country: str = ""
    """Where it was taken, as Immich found it from the coordinates (its reverse geocoding)."""
    horizon: Horizon | None = None
    """How it is turned, when it was measured (D-134)."""
    shot: str = ""
    """The number of its file (IMG_6738 of IMG_6738_01.jpg, see `shot_of`): with the same time of
    taking, the files of one shot."""
    vector: np.ndarray | None = field(default=None, compare=False, repr=False)
    """Its SigLIP 2 vector (`showrunner.slideshow.quality`), when it was looked at with it."""

    @property
    def aspect(self) -> float:
        return self.look.width / max(1, self.look.height)

    @property
    def wide(self) -> float:
        """How long it is against its other side, standing or lying."""
        return max(self.aspect, 1 / max(self.aspect, 1e-9))


_SHOT = re.compile(r"^(\D*\d+)")


def shot_of(file_name: str) -> str:
    """The number of a file: its name up to the end of its first number, in capitals (IMG_6738 of
    IMG_6738_01.jpg, of IMG_6738.CR2 and of img_6738_stitch.jpg); empty for a name without one."""
    stem = file_name.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    found = _SHOT.match(stem)
    return found.group(1).upper() if found else ""


@dataclass(frozen=True)
class Shot:
    kind: str
    """"photo", "title" or "credits"."""
    start: float
    seconds: float
    """On screen from `start`, for `seconds`, the transition into it included."""
    transition: Transition
    transition_seconds: float
    asset_id: UUID | None = None
    layout: Layout | None = None
    move: tuple[Rect, Rect] | None = None
    """Where the camera looks at the start and at the end."""
    scene: int = 0
    edit: str = ""
    """The edit of the photo in Immich, when it has one (`PlanPhoto.edit`)."""
    level: float = 0.0
    """Degrees to turn the photo clockwise by to level its horizon (D-134); the move is over
    the levelled picture."""

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        if not self.edit:
            del data["edit"]  # so that the lists of photos never edited stay as they were
        if self.level:
            data["level"] = round(self.level, 2)
        else:
            del data["level"]  # and those of photos not turned
        data["asset_id"] = str(self.asset_id) if self.asset_id else None
        data["start"] = round(self.start, 3)
        data["seconds"] = round(self.seconds, 3)
        data["transition_seconds"] = round(self.transition_seconds, 3)
        if self.move is not None:
            data["move"] = [[round(v, 4) for v in rect] for rect in self.move]
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Shot:
        move = data.get("move")
        return cls(
            kind=data["kind"],
            start=float(data["start"]),
            seconds=float(data["seconds"]),
            transition=Transition(data["transition"]),
            transition_seconds=float(data["transition_seconds"]),
            asset_id=UUID(data["asset_id"]) if data.get("asset_id") else None,
            layout=Layout(data["layout"]) if data.get("layout") else None,
            move=(_rect(move[0]), _rect(move[1])) if move else None,
            scene=int(data.get("scene", 0)),
            edit=str(data.get("edit", "")),
            level=float(data.get("level", 0.0)),
        )


@dataclass(frozen=True)
class AudioPart:
    """A stretch of a piece of music under the slideshow."""

    track: str
    """The piece: its id in the music set, or the name of the user's file."""
    source_start: float
    """Where in the piece it begins, seconds."""
    at: float
    """Where in the slideshow it begins."""
    seconds: float
    fade_in: float
    fade_out: float
    gain_db: float
    """Brings the piece to the loudness of slideshows."""

    def to_dict(self) -> dict[str, Any]:
        return {k: (round(v, 3) if isinstance(v, float) else v) for k, v in asdict(self).items()}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AudioPart:
        return cls(
            track=str(data["track"]),
            **{k: float(data[k]) for k in ("source_start", "at", "seconds", "fade_in", "fade_out")},
            gain_db=float(data["gain_db"]),
        )


@dataclass(frozen=True)
class Clip:
    album_id: UUID
    year: int
    part: int
    """1, 2… within the year; 0 when the year has one slideshow."""
    first: datetime
    last: datetime
    shots: tuple[Shot, ...]
    left_out: int
    """Photos of these months not shown: junk, near copies, too many in a scene."""
    title: str
    credits: bool
    language: str = DEFAULT_LANGUAGE
    """Of the text drawn: the months of a part, the word before the music in the credits."""
    places: tuple[str, ...] = ()
    """Where its photos were taken (`places_of`), a smaller line under the title; none when
    places are switched off or the photos have none."""
    music: tuple[AudioPart, ...] = ()
    music_credits: tuple[str, ...] = ()
    """Who made the music and under which licence, a line a piece."""
    report: dict[str, Any] = field(default_factory=dict, compare=False, repr=False)
    """Why photos were left out (`_report`): for the page only, not in the cut list."""
    trace: list[dict[str, Any]] = field(default_factory=list, compare=False, repr=False)
    """What became of each photo of its time (`_trace`): for the page only, not in the cut list."""
    piece: str = field(default="", compare=False, repr=False)
    """The id of the piece of music it was planned for (`Piece`); empty without music. The music
    itself is in `music` once it is set to it."""
    pace: float = PHOTO_SECONDS
    """About how long a photo stays (`pace_of`): the changes on the music are laid for it."""

    @property
    def seconds(self) -> float:
        return max((s.start + s.seconds for s in self.shots), default=0.0)

    @property
    def photos(self) -> list[UUID]:
        return [s.asset_id for s in self.shots if s.asset_id is not None]

    def to_dict(self) -> dict[str, Any]:
        text: dict[str, Any] = {}
        # Only when there is something to say, so that the cut list of most slideshows keeps
        # the fields it had.
        if self.language != DEFAULT_LANGUAGE:
            text["language"] = self.language
        if self.places:
            text["places"] = list(self.places)
        if self.pace != PHOTO_SECONDS:
            text["pace"] = self.pace
        return {
            "v": PLAN_VERSION,
            "album_id": str(self.album_id),
            "year": self.year,
            "part": self.part,
            "first": self.first.isoformat(),
            "last": self.last.isoformat(),
            "title": self.title,
            "credits": self.credits,
            "left_out": self.left_out,
            "shots": [s.to_dict() for s in self.shots],
            "music": [m.to_dict() for m in self.music],
            "music_credits": list(self.music_credits),
            **text,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Clip:
        return cls(
            album_id=UUID(data["album_id"]),
            year=int(data["year"]),
            part=int(data["part"]),
            first=datetime.fromisoformat(data["first"]),
            last=datetime.fromisoformat(data["last"]),
            shots=tuple(Shot.from_dict(s) for s in data["shots"]),
            left_out=int(data["left_out"]),
            title=data["title"],
            credits=bool(data["credits"]),
            music=tuple(AudioPart.from_dict(m) for m in data.get("music", [])),
            music_credits=tuple(data.get("music_credits", [])),
            language=data.get("language", DEFAULT_LANGUAGE),
            places=tuple(data.get("places", [])),
            pace=float(data.get("pace", PHOTO_SECONDS)),
        )

    @property
    def when(self) -> str:
        """The date under the title, on a line of its own (an album may have a date in its
        name): the year, the months of a part (`March-July 2024` with an en dash, in the
        language of the slideshow), the years of a slideshow of the whole album."""
        if self.year == WHOLE_ALBUM:
            return years(self.first, self.last)
        if self.part:
            return months(self.first.month, self.last.month, self.year, self.language)
        return str(self.year)

    @property
    def under_title(self) -> tuple[str, ...]:
        """The lines under the title, each smaller: the date, then the places."""
        return (self.when, " · ".join(self.places)) if self.places else (self.when,)

    @property
    def version(self) -> str:
        data = json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True).encode()
        return f"show-{hashlib.sha256(data).hexdigest()[:32]}"


@dataclass(frozen=True)
class Piece:
    """A piece of music a slideshow may be planned for: its id, how long it sounds, and how
    many photos it holds when its changes are set in advance (`score.photos_for`)."""

    id: str
    seconds: float
    photos: int | None = None


def holds(seconds: float, credits: bool, pace: float = PHOTO_SECONDS) -> int:
    """How many photos a piece of `seconds` holds, at `pace` seconds each, after the title and
    the credits."""
    room = seconds - TITLE_SECONDS - (CREDITS_SECONDS if credits else 0.0)
    return max(1, int(room // pace))


def _holds(piece: Piece, credits: bool, pace: float = PHOTO_SECONDS) -> int:
    return piece.photos if piece.photos else holds(piece.seconds, credits, pace)


def pace_of(photos: Sequence[PlanPhoto]) -> float:
    """How long a photo of these stays, about: CALM_SECONDS when CALM_SHARE of them or more show
    no face (D-141), else PHOTO_SECONDS."""
    if not photos:
        return PHOTO_SECONDS
    empty = sum(1 for p in photos if not p.look.frame.faces)
    return CALM_SECONDS if empty >= CALM_SHARE * len(photos) else PHOTO_SECONDS


def _rect(values: Sequence[float]) -> Rect:
    return (float(values[0]), float(values[1]), float(values[2]), float(values[3]))


# --- the plan -------------------------------------------------------------------------------


def plan_album(
    album_id: UUID,
    title: str,
    photos: Sequence[PlanPhoto],
    *,
    seed: int = 0,
    credits: bool = True,
    whole: bool = False,
    language: str = DEFAULT_LANGUAGE,
    places: bool = False,
    level: bool = False,
    pieces: Sequence[Piece] = (),
    pace: float = PHOTO_SECONDS,
    cull: bool = True,
    order: str = TIME,
) -> list[Clip]:
    """The slideshows of an album: one per year (or several for a long year), oldest first;
    `whole` (an album that is one season): its years together, as the year WHOLE_ALBUM;
    `places`: the title of each names where its photos were taken; `level`: photos with a tilted
    horizon are turned level (D-134); `pieces`: the music in the order the album uses it, each
    slideshow planned for the next that suits it (`_piece`); none, NO_MUSIC_SECONDS each; `pace`:
    about how long a photo stays (`pace_of`); `cull`: poor photos left out and, when there are
    more than the music holds, the best chosen; without it (an album chosen by hand) every photo
    but near copies and junk is shown, on more or longer music (D-141); `order`: TIME or
    MEANING."""
    clips: list[Clip] = []
    turn = 0
    photos = _redated(photos)
    by_year: dict[int, list[PlanPhoto]] = {}
    for photo in sorted(photos, key=lambda p: (p.taken, str(p.asset_id))):
        by_year.setdefault(WHOLE_ALBUM if whole else photo.taken.year, []).append(photo)
    for year, every in sorted(by_year.items()):
        fates: dict[UUID, str] = {}
        groups: dict[UUID, UUID] = {}
        cut: list[list[PlanPhoto]] = []
        kept_days: list[list[list[PlanPhoto]]] = []
        for one_day in _days(every):
            day_scenes = scenes(one_day)
            cut += day_scenes
            kept = [_keep(scene, fates, groups, cull=cull) for scene in day_scenes]
            kept_days.append([scene for scene in kept if scene])
        kept_days = [d for d in kept_days if d]
        count = sum(len(scene) for d in kept_days for scene in d)
        if count < MIN_PHOTOS:
            continue
        worth = _worth([p for d in kept_days for scene in d for p in scene]) if cull else None
        parts: list[Timed] = []
        planned: list[str] = []
        stretches = math.ceil(count / CLIP_PHOTOS)
        if not cull:
            # Every photo shown: as many slideshows as the longest music needs to hold them.
            longest = max(
                (_holds(p, credits, pace) for p in pieces),
                default=holds(NO_MUSIC_SECONDS, credits, pace),
            )
            stretches = max(stretches, math.ceil(count / longest))
        for stretch in _stretches(kept_days, stretches):
            sizes = [sum(len(s) for s in d) for d in stretch]
            piece, turn = _piece(pieces, turn, sum(sizes), credits, pace, every=not cull)
            shares = _shares(sizes, _holds(piece, credits, pace))
            chosen_days = [
                _choose(d, share, fates, worth) if worth is not None else _pick(d, share, fates)
                for d, share in zip(stretch, shares, strict=True)
            ]
            ordered = (
                [_by_meaning([p for d in chosen_days for scene in d for p in scene])]
                if order == MEANING
                else [_regroup(scene) for d in chosen_days for scene in d]
            )
            timed = [
                [(p, _seconds(p, len(scene) if order == TIME else 0, seed, pace)) for p in scene]
                for scene in ordered
            ]
            # Changes set in advance give each photo its place: no need to fill.
            parts.append(timed if piece.photos else _fill(timed, piece.seconds, credits))
            planned.append(piece.id)
        starts = [min(p.taken for scene in part for p, _ in scene) for part in parts]
        for index, part in enumerate(parts, start=1):
            shown = {p.asset_id for scene in part for p, _ in scene}
            first = starts[index - 1]
            last = max(p.taken for scene in part for p, _ in scene)
            # A photo left out counts for the part it falls in: from the first photo of this part
            # (the beginning of the year for the first) to the first photo of the next.
            begin = first if index > 1 else datetime.min
            end = starts[index] if index < len(parts) else datetime.max
            span = [p for p in every if begin <= p.taken < end]
            clips.append(
                Clip(
                    album_id=album_id,
                    year=year,
                    part=index if len(parts) > 1 else 0,
                    first=first,
                    last=last,
                    shots=_shots(part, title, seed, credits, level),
                    left_out=sum(1 for p in span if p.asset_id not in shown),
                    title=title,
                    credits=credits,
                    language=language,
                    places=places_of([p for scene in part for p, _ in scene]) if places else (),
                    report=_report(span, shown, fates, sum(1 for s in cut if s[0] in span)),
                    trace=_trace(span, shown, fates, groups, cut),
                    piece=planned[index - 1],
                    pace=pace,
                )
            )
    return clips


def _piece(
    pieces: Sequence[Piece],
    turn: int,
    photos: int,
    credits: bool,
    pace: float = PHOTO_SECONDS,
    *,
    every: bool = False,
) -> tuple[Piece, int]:
    """The piece for a slideshow of at most `photos` photos, from piece `turn` on, and where the
    next slideshow goes on from: the next piece when the photos fill it; else the longest the
    photos fill; else the shortest, which ends early (D-130). With `every` (every photo is to
    be shown): the next piece when it holds them all; else the shortest that does, ending early;
    else the longest. Without music, NO_MUSIC_SECONDS."""
    if not pieces:
        return Piece("", NO_MUSIC_SECONDS), turn
    order = [(turn + i) % len(pieces) for i in range(len(pieces))]
    if every:
        room = [i for i in order if _holds(pieces[i], credits, pace) >= photos]
        if room and room[0] == order[0]:
            chosen = order[0]
        elif room:
            chosen = min(room, key=lambda i: (pieces[i].seconds, order.index(i)))
        else:
            chosen = max(order, key=lambda i: (_holds(pieces[i], credits, pace), -order.index(i)))
        return pieces[chosen], (chosen + 1) % len(pieces)
    filled = [i for i in order if _holds(pieces[i], credits, pace) <= photos]
    if filled and filled[0] == order[0]:
        chosen = order[0]
    elif filled:
        chosen = max(filled, key=lambda i: (pieces[i].seconds, -order.index(i)))
    else:
        chosen = min(order, key=lambda i: (pieces[i].seconds, order.index(i)))
    return pieces[chosen], (chosen + 1) % len(pieces)


def _fill(scenes: Timed, seconds: float, credits: bool) -> Timed:
    """The photos made longer or shorter, all alike, so that the title, they and the credits
    last `seconds`: when FILL allows it."""
    room = seconds - TITLE_SECONDS - (CREDITS_SECONDS if credits else 0.0)
    total = sum(s for scene in scenes for _, s in scene)
    scale = room / total if total else 1.0
    if not FILL[0] <= scale <= FILL[1]:
        return scenes
    return [[(p, s * scale) for p, s in scene] for scene in scenes]


def _report(
    span: Sequence[PlanPhoto], shown: set[UUID], fates: dict[UUID, str], scene_count: int
) -> dict[str, Any]:
    """Why the photos of a slideshow were left out, in all and day by day (for the page; not
    part of the cut list, so it draws nothing again)."""
    reasons: dict[str, int] = {}
    days: dict[str, dict[str, int]] = {}
    for p in span:
        fate = "shown" if p.asset_id in shown else fates.get(p.asset_id, "other")
        day = days.setdefault(f"{p.taken:%Y-%m-%d}", {"photos": 0})
        day["photos"] += 1
        day[fate] = day.get(fate, 0) + 1
        if fate != "shown":
            reasons[fate] = reasons.get(fate, 0) + 1
    return {
        "reasons": reasons,
        "scenes": scene_count,
        "days": [{"date": d, **counts} for d, counts in sorted(days.items())],
    }


def _trace(
    span: Sequence[PlanPhoto],
    shown: set[UUID],
    fates: dict[UUID, str],
    groups: dict[UUID, UUID],
    cut: Sequence[Sequence[PlanPhoto]],
) -> list[dict[str, Any]]:
    """Each photo of a slideshow's time, in the order of taking: when it was taken, its scene,
    the photo of its group of near copies, what became of it and its score (for the page)."""
    scene_of = {p.asset_id: index for index, scene in enumerate(cut) for p in scene}
    by_id = {p.asset_id: p for p in span}
    result = []
    previous: PlanPhoto | None = None
    for p in span:
        # How alike: to the photo of its group, or else to the photo taken before it.
        other = by_id.get(groups.get(p.asset_id, p.asset_id)) if p.asset_id in groups else previous
        like = (
            round(similarity(p.embedding, other.embedding), 3)
            if other is not None
            and other is not p
            and p.embedding is not None
            and other.embedding is not None
            else None
        )
        result.append(
            {
                "id": str(p.asset_id),
                "taken": p.taken.isoformat(timespec="seconds"),
                "scene": scene_of.get(p.asset_id, 0),
                "group": str(groups[p.asset_id]) if p.asset_id in groups else None,
                "fate": "shown" if p.asset_id in shown else fates.get(p.asset_id, "other"),
                "score": round(p.look.score, 3),
                "quality": round(p.look.frame.quality.score, 3),
                "faces": len(p.look.frame.faces),
                "like": like,
                "junk": round(shares(p.embedding).get("junk", 0.0), 3)
                if p.embedding is not None
                else None,
                "edit": p.edit or None,
            }
        )
        previous = p
    return result


def scenes(photos: Sequence[PlanPhoto]) -> list[list[PlanPhoto]]:
    """Photos in the order of taking, cut where a pause or a move is long."""
    result: list[list[PlanPhoto]] = []
    for photo in sorted(photos, key=lambda p: (p.taken, str(p.asset_id))):
        if result:
            previous = result[-1][-1]
            gap = photo.taken - previous.taken
            moved = _km(previous, photo)
            if gap <= SCENE_GAP and (moved is None or moved <= SCENE_DISTANCE_KM):
                result[-1].append(photo)
                continue
        result.append([photo])
    return result


def _km(a: PlanPhoto, b: PlanPhoto) -> float | None:
    if None in (a.latitude, a.longitude, b.latitude, b.longitude):
        return None
    lat1, lon1, lat2, lon2 = map(
        math.radians,
        (a.latitude or 0.0, a.longitude or 0.0, b.latitude or 0.0, b.longitude or 0.0),
    )
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * 6371.0 * math.asin(math.sqrt(h))


MAX_PLACES = 3
PLACE_SHARE = 0.05
"""A place with fewer of the photos than this (of those with a place) is passed by: a stop on
the way, not where the slideshow is."""


class Placed(Protocol):
    """Anything with the place it was taken: a photo of the plan, a photo of Immich."""

    @property
    def city(self) -> str: ...
    @property
    def country(self) -> str: ...


def places_of(photos: Sequence[Placed]) -> tuple[str, ...]:
    """Where the photos shown were taken, in the order they come: their cities (the country of a
    photo with no city), up to MAX_PLACES of those with the most photos; when there are more
    cities than that and they are in more than one country, the countries instead."""
    named = [(p.city.strip(), p.country.strip()) for p in photos]
    named = [(city or country, country) for city, country in named if city or country]
    if not named:
        return ()
    cities = _most([city for city, _ in named])
    if len(cities) > MAX_PLACES and len({country for _, country in named if country}) > 1:
        cities = _most([country or city for city, country in named])
    return tuple(cities[:MAX_PLACES]) if len(cities) <= MAX_PLACES else _top(cities, named)


def _most(names: Sequence[str]) -> list[str]:
    """The names in the order they first come, without those of too few photos (the one with
    the most always stays)."""
    counts: dict[str, int] = {}
    for name in names:
        counts[name] = counts.get(name, 0) + 1
    top = max(counts.values())
    return [n for n, c in counts.items() if c == top or c >= PLACE_SHARE * len(names)]


def _top(names: list[str], named: Sequence[tuple[str, str]]) -> tuple[str, ...]:
    """MAX_PLACES of `names` with the most photos, in the order they first come."""
    counts = {n: 0 for n in names}
    for city, country in named:
        for key in (city, country):
            if key in counts:
                counts[key] += 1
                break
    chosen = set(sorted(names, key=lambda n: -counts[n])[:MAX_PLACES])
    return tuple(n for n in names if n in chosen)


def years(first: datetime, last: datetime) -> str:
    """`2024`, or `2019-2024` (with an en dash)."""
    if first.year == last.year:
        return str(first.year)
    return f"{first.year}\N{EN DASH}{last.year}"


def _days(photos: Sequence[PlanPhoto]) -> list[list[PlanPhoto]]:
    """The photos (in the order of taking) by the day they were taken."""
    result: dict[object, list[PlanPhoto]] = {}
    for photo in photos:
        result.setdefault(photo.taken.date(), []).append(photo)
    return list(result.values())


def _shares(sizes: Sequence[int], budget: int) -> list[int]:
    """How many photos each day gives, of the `sizes` left after near copies and junk: all of
    them when `budget` holds them; else each day min(n, k x sqrt(n)), k such that the budget is
    full (a day of a few gives them all, a busy day more but not in proportion)."""
    if sum(sizes) <= budget:
        return list(sizes)
    low, high = 0.0, max(math.sqrt(n) for n in sizes)
    for _ in range(60):
        k = (low + high) / 2
        if sum(min(n, k * math.sqrt(n)) for n in sizes) < budget:
            low = k
        else:
            high = k
    raw = [min(n, high * math.sqrt(n)) for n in sizes]
    shares = [max(1, math.floor(r)) if n else 0 for n, r in zip(sizes, raw, strict=True)]
    # What rounding left, to the days closest to their next photo.
    order = sorted(range(len(sizes)), key=lambda i: (-(raw[i] - math.floor(raw[i])), i))
    for i in order:
        if sum(shares) >= budget:
            break
        if shares[i] < sizes[i]:
            shares[i] += 1
    return shares


def _pick(
    day_scenes: Sequence[Sequence[PlanPhoto]], share: int, fates: dict[UUID, str]
) -> list[list[PlanPhoto]]:
    """The best photos of a day, `share` of them, shared among its scenes by their size (each
    scene one at least, while there are enough); in the order of taking. The rest are noted as
    "scene" (over the share)."""
    counts = [0] * len(day_scenes)
    # Every scene its first photo, the largest scenes first when there are too few.
    order = sorted(range(len(day_scenes)), key=lambda i: (-len(day_scenes[i]), i))
    for i in order[:share]:
        counts[i] = 1
    # The rest in proportion to the size of the scenes (highest averages).
    for _ in range(share - sum(counts)):
        free = [i for i in range(len(day_scenes)) if counts[i] < len(day_scenes[i])]
        if not free:
            break
        best = max(free, key=lambda i: (len(day_scenes[i]) / (counts[i] + 1), -i))
        counts[best] += 1
    result = []
    for scene, count in zip(day_scenes, counts, strict=True):
        keep = {p.asset_id for p in _unlike(scene, count)}
        for p in scene:
            if p.asset_id not in keep:
                fates[p.asset_id] = "scene"
        if keep:
            result.append([p for p in scene if p.asset_id in keep])
    return result


def _worth(photos: Sequence[PlanPhoto]) -> dict[UUID, float] | None:
    """What each photo of a year is worth choosing (D-136): how much SigLIP 2 finds it worth
    showing and how good it is as a picture (sharp, well exposed, faces: `look.score`), each
    against the photos of the year, a little more with people. None when a photo has no vector:
    the choice by scenes, as before."""
    if not photos or any(p.vector is None for p in photos):
        return None
    shown = _spread(np.array([worth_of(p.vector) for p in photos if p.vector is not None]))
    good = _spread(np.array([p.look.score for p in photos]))
    return {
        p.asset_id: float(shown[i] + good[i]) + (FACE_WORTH if p.look.frame.faces else 0.0)
        for i, p in enumerate(photos)
    }


def _spread(values: np.ndarray) -> np.ndarray:
    """Values in spreads from their mean (all 0 when they are all the same)."""
    deviation = float(values.std())
    return (values - values.mean()) / deviation if deviation > 1e-9 else np.zeros_like(values)


def _choose(
    day_scenes: Sequence[Sequence[PlanPhoto]],
    share: int,
    fates: dict[UUID, str],
    worth: dict[UUID, float],
) -> list[list[PlanPhoto]]:
    """The photos of a day, `share` of them, chosen one by one (D-136): each time the one worth
    most, less what it costs to show it after those chosen (PLACE_PENALTY, LIKE_PENALTY); in the
    order of taking, by scene. The rest are noted as "scene" (over the share)."""
    day = [p for scene in day_scenes for p in scene]
    if share >= len(day):
        return [list(scene) for scene in day_scenes if scene]
    vectors = np.array([_unit_vector(p.vector) for p in day if p.vector is not None])
    alike = vectors @ vectors.T
    place = places(alike)
    value = np.array([worth[p.asset_id] for p in day])
    taken_of_place = np.zeros(int(place.max()) + 1)
    nearest = np.zeros(len(day))
    open_ = np.ones(len(day), dtype=bool)
    for _ in range(share):
        cost = PLACE_PENALTY * taken_of_place[place] + LIKE_PENALTY * np.clip(
            (nearest - LIKE_FROM) / (1 - LIKE_FROM), 0.0, None
        )
        best = int(np.argmax(np.where(open_, value - cost, -np.inf)))
        open_[best] = False
        taken_of_place[place[best]] += 1
        nearest = np.maximum(nearest, alike[:, best])
    keep = {p.asset_id for p, still in zip(day, open_, strict=True) if not still}
    result = []
    for scene in day_scenes:
        for p in scene:
            if p.asset_id not in keep:
                fates[p.asset_id] = "scene"
        chosen = [p for p in scene if p.asset_id in keep]
        if chosen:
            result.append(chosen)
    return result


def places(alike: np.ndarray) -> np.ndarray:
    """The place (or theme) of each photo, from their likeness to each other: groups joined two
    by two while their average likeness is at least PLACE_SIMILARITY (average linkage)."""
    count = alike.shape[0]
    link = alike.astype(np.float64).copy()
    np.fill_diagonal(link, -np.inf)
    size = np.ones(count)
    group = np.arange(count)
    for _ in range(count - 1):
        a, b = divmod(int(np.argmax(link)), count)
        if link[a, b] < PLACE_SIMILARITY:
            break
        # b joins a: its likeness to the others, by the sizes of the two (Lance-Williams).
        merged = (size[a] * link[a] + size[b] * link[b]) / (size[a] + size[b])
        link[a], link[:, a] = merged, merged
        link[b], link[:, b] = -np.inf, -np.inf
        link[a, a] = -np.inf
        size[a] += size[b]
        group[group == b] = a
    _, numbered = np.unique(group, return_inverse=True)
    return np.asarray(numbered, dtype=np.int64)


def _unit_vector(vector: np.ndarray | None) -> np.ndarray:
    assert vector is not None
    norm = float(np.linalg.norm(vector))
    return vector / norm if norm > 0 else vector


def _unlike(scene: Sequence[PlanPhoto], count: int) -> list[PlanPhoto]:
    """`count` photos of a scene (in the order of taking) spread over its whole time: the scene
    in `count` runs of about as many photos each (more where more were taken), from each the
    best photo unlike those chosen before (DIVERSE), or else its best."""
    if count >= len(scene):
        return list(scene)
    if count <= 0:
        return []
    chosen: list[PlanPhoto] = []
    bounds = [round(i * len(scene) / count) for i in range(count + 1)]
    for a, b in pairwise(bounds):
        ranked = sorted(scene[a:b], key=lambda p: (-_score(p), str(p.asset_id)))
        unlike = [
            p
            for p in ranked
            if p.embedding is None
            or all(
                other.embedding is None or similarity(p.embedding, other.embedding) < DIVERSE
                for other in chosen
            )
        ]
        chosen.append((unlike or ranked)[0])
    return chosen


def _keep(
    scene: Sequence[PlanPhoto],
    fates: dict[UUID, str] | None = None,
    groups: dict[UUID, UUID] | None = None,
    *,
    cull: bool = True,
) -> list[PlanPhoto]:
    """The photos of a scene that may go into the slideshow, in the order of taking: without
    junk, near copies and (when there are better ones) poor photos. `fates` learns why each
    photo left out was left out: "junk", "series" or "poor"; `groups`, the photo each near copy
    gave way to (and that photo itself). Without `cull`, poor photos stay (D-141)."""
    fate = fates if fates is not None else {}
    group = groups if groups is not None else {}
    kept = []
    for p in scene:
        # A face is never junk: people posing by a sign or a shop window are what a trip is.
        if p.embedding is not None and not p.look.frame.faces and is_junk(p.embedding):
            fate[p.asset_id] = "junk"
        else:
            kept.append(p)
    # The files of one shot first, then runs of near copies; on the page both are near copies.
    shots = versions(kept)
    kept = [_version(shot) for shot in shots]
    members = {one.asset_id: shot for one, shot in zip(kept, shots, strict=True)}
    runs = series(kept)
    kept = [max(run, key=_score) for run in runs]
    for run, kept_one in zip(runs, kept, strict=True):
        every = [p for one in run for p in members[one.asset_id]]
        for p in every:
            if len(every) > 1:
                group[p.asset_id] = kept_one.asset_id
            if p is not kept_one:
                fate[p.asset_id] = "series"
    good = [p for p in kept if p.look.score >= POOR]
    if cull and len(good) >= 3:
        for p in kept:
            if p.look.score < POOR:
                fate[p.asset_id] = "poor"
        kept = good
    return kept


def versions(photos: Sequence[PlanPhoto]) -> list[list[PlanPhoto]]:
    """The photos grouped by shot, in the order of the first of each: the files with the same
    number taken at the same time, alike enough (`VERSION_SIMILARITY`) to the first of them."""
    result: list[list[PlanPhoto]] = []
    open_shots: dict[tuple[str, datetime], list[list[PlanPhoto]]] = {}
    for photo in photos:
        if photo.shot:
            for shot in open_shots.get((photo.shot, photo.taken), []):
                if _one_shot(shot[0], photo):
                    shot.append(photo)
                    break
            else:
                result.append([photo])
                open_shots.setdefault((photo.shot, photo.taken), []).append(result[-1])
        else:
            result.append([photo])
    return result


def _redated(photos: Sequence[PlanPhoto]) -> list[PlanPhoto]:
    """The photos, each file of a shot found at another time dated as the first file of its
    shot: an edit saved weeks later, or a copy with another time zone, is then one shot with it
    (`versions`), shown at the time it was taken (D-140)."""
    first: dict[str, list[PlanPhoto]] = {}
    dated: dict[UUID, datetime] = {}
    for photo in sorted(photos, key=lambda p: (p.taken, str(p.asset_id))):
        if not photo.shot or photo.vector is None or _DATE.search(photo.shot):
            continue
        for earlier in first.get(photo.shot, []):
            if earlier.taken != photo.taken and float(
                np.dot(earlier.vector, photo.vector)  # type: ignore[arg-type]
            ) >= EDIT_SIMILARITY * _norms(earlier.vector, photo.vector):  # type: ignore[arg-type]
                dated[photo.asset_id] = dated.get(earlier.asset_id, earlier.taken)
                break
        else:
            first.setdefault(photo.shot, []).append(photo)
    return [replace(p, taken=dated[p.asset_id]) if p.asset_id in dated else p for p in photos]


_DATE = re.compile(r"(?<!\d)(19|20)\d{6}$")
"""A number of file that is a date: phones name their photos by the day."""


def _one_shot(a: PlanPhoto, b: PlanPhoto) -> bool:
    if a.vector is not None and b.vector is not None:
        return float(np.dot(a.vector, b.vector)) >= VERSION_SIMILARITY * _norms(a.vector, b.vector)
    if a.embedding is not None and b.embedding is not None:
        return similarity(a.embedding, b.embedding) >= VERSION_SIMILARITY
    return True


def _version(shot: Sequence[PlanPhoto]) -> PlanPhoto:
    """The file a shot is shown by: a stitched panorama when there is one, else the best."""
    return max(shot, key=lambda p: (p.wide >= PANORAMA, _score(p)))


def series(photos: Sequence[PlanPhoto]) -> list[list[PlanPhoto]]:
    """Runs of near copies taken one after another. Each photo is measured against the first of
    its run: compared with the one before, a walk where every photo looks like the last would
    become one run, and a whole day one photo."""
    result: list[list[PlanPhoto]] = []
    for photo in photos:
        if result:
            run = result[-1]
            first, last = run[0], run[-1]
            if (
                photo.taken - last.taken <= SERIES_GAP
                and photo.taken - first.taken <= SERIES_WINDOW
                and _near_copies(
                    first,
                    photo,
                    close=photo.taken - first.taken <= SERIES_CLOSE,
                    quick=photo.taken - last.taken <= TWIN_GAP,
                )
            ):
                run.append(photo)
                continue
        result.append([photo])
    return result


def _near_copies(a: PlanPhoto, b: PlanPhoto, close: bool = False, quick: bool = False) -> bool:
    if a.vector is not None and b.vector is not None:
        limit = TWIN_VECTOR_SIMILARITY if quick else SERIES_VECTOR_SIMILARITY
        return float(np.dot(a.vector, b.vector)) >= limit * _norms(a.vector, b.vector)
    if a.embedding is not None and b.embedding is not None:
        limit = SERIES_CLOSE_SIMILARITY if close else SERIES_SIMILARITY
        return similarity(a.embedding, b.embedding) >= limit
    return (
        distance(a.look.phash, b.look.phash) <= SERIES_HASH_BITS
        and likeness(a.look.frame, b.look.frame) >= SERIES_LIKENESS
    )


def _norms(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(a) * np.linalg.norm(b)) or 1.0


def _score(photo: PlanPhoto) -> float:
    return photo.look.score


def _seconds(photo: PlanPhoto, scene_size: int, seed: int, pace: float = PHOTO_SECONDS) -> float:
    seconds = pace
    faces = len(photo.look.frame.faces)
    if faces >= 3:
        seconds += 0.5
    if photo.aspect >= PANORAMA:
        seconds += 1.0
    if scene_size >= BUSY_SCENE:
        seconds -= 0.5
    # A little unevenness, the same every time: a rhythm that is not mechanical.
    seconds += (_unit(photo.asset_id, seed, "t") - 0.5) * 0.5
    span = pace / PHOTO_SECONDS
    return min(MAX_SECONDS * span, max(MIN_SECONDS * span, seconds))


def _unit(asset_id: UUID, seed: int, salt: str) -> float:
    digest = hashlib.sha256(f"{asset_id}/{seed}/{salt}".encode()).digest()
    return int.from_bytes(digest[:4], "big") / 2**32


Timed = list[list[tuple[PlanPhoto, float]]]
"""Scenes of photos with their seconds."""


Day = list[list[PlanPhoto]]
"""The scenes of a day."""


def _stretches(days: Sequence[Day], count: int) -> list[list[Day]]:
    """The days of a season (each its scenes) in `count` stretches of time with about as many
    photos: cut between days where it can be, else between the scenes of a day, else at the
    longest pause or move of a scene (D-108)."""
    if count <= 1:
        return [list(days)]
    # Pieces to cut between: scenes, a long scene in pieces; each with what a cut before it costs.
    pieces: list[tuple[int, int, list[PlanPhoto], float]] = []
    total = sum(len(scene) for d in days for scene in d)
    for day_of, d in enumerate(days):
        for position, scene in enumerate(d):
            for index, chunk in enumerate(_pieces(scene, max(1, total // count // 2))):
                cost = 0.0 if position == 0 and index == 0 else CUT_IN_DAY
                if index:
                    cost = CUT_IN_SCENE
                pieces.append((day_of, position, chunk, cost))
    count = min(count, len(pieces))
    cuts = _balanced(
        [len(chunk) for _, _, chunk, _ in pieces],
        count,
        math.inf,
        [cost for _, _, _, cost in pieces],
    )
    bounds = [0, *(cuts or []), len(pieces)]
    stretches: list[list[Day]] = []
    for a, b in pairwise(bounds):
        stretch: list[Day] = []
        last: tuple[int, int] | None = None
        for day_of, scene_of, chunk, _ in pieces[a:b]:
            # Pieces of one scene in one stretch are one scene again, of one day one day.
            if last == (day_of, scene_of):
                stretch[-1][-1] = stretch[-1][-1] + chunk
            elif last is not None and last[0] == day_of:
                stretch[-1].append(list(chunk))
            else:
                stretch.append([list(chunk)])
            last = (day_of, scene_of)
        stretches.append(stretch)
    return stretches


def _pieces(scene: list[PlanPhoto], longest: int) -> list[list[PlanPhoto]]:
    """A scene of more than `longest` photos in pieces of at most that many, cut at its longest
    pauses and moves; a smaller scene whole."""

    def cut(piece: list[PlanPhoto]) -> list[list[PlanPhoto]]:
        if len(piece) <= longest:
            return [piece]

        def weight(i: int) -> float:
            before, after = piece[i - 1], piece[i]
            minutes = (after.taken - before.taken).total_seconds() / 60
            moved = _km(before, after) or 0.0
            # Away from the ends, so that no piece is a photo or two.
            middle = min(i, len(piece) - i) / len(piece)
            return (minutes + MOVE_MINUTES_PER_KM * moved) * (0.5 + middle)

        at = max(range(1, len(piece)), key=weight)
        return cut(piece[:at]) + cut(piece[at:])

    return cut(scene)


def _balanced(
    lengths: Sequence[float], count: int, fits: float, costs: Sequence[float] | None = None
) -> list[int] | None:
    """Where to cut `lengths` (in order) into `count` runs, none longer than `fits`, as equal as
    can be (least sum of squares off the mean, plus `costs[j]` for a cut before piece j); None
    when they do not fit."""
    n = len(lengths)
    prefix = [0.0]
    for length in lengths:
        prefix.append(prefix[-1] + length)
    mean = prefix[-1] / count
    inf = float("inf")
    # cost[k][i]: the best for the first i days in k runs; back[k][i]: where the last run starts.
    cost = [[inf] * (n + 1) for _ in range(count + 1)]
    back = [[0] * (n + 1) for _ in range(count + 1)]
    cost[0][0] = 0.0
    for k in range(1, count + 1):
        for i in range(k, n - (count - k) + 1):
            for j in range(i - 1, k - 2, -1):
                run = prefix[i] - prefix[j]
                if run > fits:
                    break
                if cost[k - 1][j] < inf:
                    value = cost[k - 1][j] + (run - mean) ** 2
                    if costs is not None and j:
                        value += costs[j]
                    if value < cost[k][i]:
                        cost[k][i], back[k][i] = value, j
    if cost[count][n] == inf:
        return None
    cuts: list[int] = []
    i = n
    for _ in range(count):
        i = back[count - len(cuts)][i]
        cuts.append(i)
    return sorted(cuts)[1:]


def _shots(
    part: Timed, title: str, seed: int, credits: bool, level: bool = False
) -> tuple[Shot, ...]:
    shots: list[Shot] = [
        Shot("title", 0.0, TITLE_SECONDS, Transition.CUT, 0.0, scene=0),
    ]
    end = TITLE_SECONDS
    index = 0
    previous: PlanPhoto | None = None
    for scene_number, scene in enumerate(part, start=1):
        for position, (photo, seconds) in enumerate(scene):
            if previous is None or position == 0:
                transition, overlap = Transition.FADE_BLACK, FADE_BLACK_SECONDS
            else:
                transition, overlap = Transition.DISSOLVE, _dissolve(previous, photo)
            start = end - overlap
            turn = level_of(photo) if level else 0.0
            layout, move = camera(photo, index, seed, turn)
            shots.append(
                Shot(
                    "photo",
                    start,
                    seconds + overlap,
                    transition,
                    overlap,
                    asset_id=photo.asset_id,
                    layout=layout,
                    move=move,
                    scene=scene_number,
                    edit=photo.edit,
                    level=turn,
                )
            )
            end = start + seconds + overlap
            previous = photo
            index += 1
    if credits:
        shots.append(
            Shot(
                "credits",
                end - FADE_BLACK_SECONDS,
                CREDITS_SECONDS + FADE_BLACK_SECONDS,
                Transition.FADE_BLACK,
                FADE_BLACK_SECONDS,
                scene=len(part) + 1,
            )
        )
    return tuple(shots)


def _dissolve(a: PlanPhoto, b: PlanPhoto) -> float:
    """Longer between photos alike; the shortest between photos of another shape (a standing one
    over its blurred copy after a lying one shows two frames through each other) or far apart in
    their light (D-139)."""
    if _shape(a) != _shape(b) or apart(a, b) > FAR_APART:
        return DISSOLVE_MIN
    if a.embedding is not None and b.embedding is not None:
        alike = (similarity(a.embedding, b.embedding) - 0.6) / 0.35
    else:
        alike = (likeness(a.look.frame, b.look.frame) - 0.7) / 0.3
    alike = min(1.0, max(0.0, alike))
    return DISSOLVE_MIN + (DISSOLVE_MAX - DISSOLVE_MIN) * alike


def _shape(photo: PlanPhoto) -> Layout:
    """How the photo fills the screen: standing (over a blurred copy), lying or a panorama."""
    if photo.aspect < STANDING:
        return Layout.BLURRED
    return Layout.PAN if photo.aspect >= PANORAMA else Layout.FILL


def apart(a: PlanPhoto, b: PlanPhoto) -> float:
    """How far apart two photos are as pictures: the layout of their light, their overall light
    and colour. 0 the same; 0.6 and more far apart."""
    x = np.asarray(a.look.frame.signature, np.float32).reshape(-1, 3) / 255
    y = np.asarray(b.look.frame.signature, np.float32).reshape(-1, 3) / 255
    lx, ly = x @ _LUMA, y @ _LUMA
    layout = float(np.abs((lx - lx.mean()) - (ly - ly.mean())).mean())
    light = abs(float(lx.mean() - ly.mean()))
    colour = float(np.abs(x.mean(0) - y.mean(0)).mean())
    return layout + light + colour


_LUMA = np.array([0.299, 0.587, 0.114], np.float32)


def _by_meaning(photos: list[PlanPhoto]) -> list[PlanPhoto]:
    """The photos each next to the one most like it in meaning (D-141): an open path through
    them by their SigLIP 2 vectors from the first taken (nearest next, then 2-opt), regrouped
    for shape and light (`_regroup`), with no more than CLOSE_RUN close shots in a row. In the
    order of taking when some have no vector."""
    if len(photos) < 3 or any(p.vector is None for p in photos):
        return photos
    v = np.array([_unit_vector(p.vector) for p in photos])
    cost = 1.0 - v @ v.T
    order = [0]
    left = set(range(1, len(photos)))
    while left:
        nearest = min(left, key=lambda j: (cost[order[-1], j], j))
        order.append(nearest)
        left.remove(nearest)
    better = True
    while better:
        better = False
        for i in range(1, len(order) - 1):
            for k in range(i + 1, len(order)):
                a, b, c = order[i - 1], order[i], order[k]
                d = order[k + 1] if k + 1 < len(order) else None
                before = cost[a, b] + (cost[c, d] if d is not None else 0.0)
                after = cost[a, c] + (cost[b, d] if d is not None else 0.0)
                if after < before - 1e-9:
                    order[i : k + 1] = order[i : k + 1][::-1]
                    better = True
    return _apart_close(_regroup([photos[i] for i in order]))


def _close(photo: PlanPhoto) -> bool:
    return sum(f.area for f in photo.look.frame.faces) > CLOSE


def _apart_close(photos: list[PlanPhoto]) -> list[PlanPhoto]:
    """The photos with no more than CLOSE_RUN close shots in a row: the next photo that is not
    one is brought forward to break a longer run."""
    result = list(photos)
    run = 0
    for i in range(len(result)):
        if not _close(result[i]):
            run = 0
            continue
        run += 1
        if run > CLOSE_RUN:
            wide = next((k for k in range(i + 1, len(result)) if not _close(result[k])), None)
            if wide is None:
                break
            result.insert(i, result.pop(wide))
            run = 0
    return result


def _regroup(scene: list[PlanPhoto]) -> list[PlanPhoto]:
    """The photos of a scene in their time, each moved by at most REACH places where that makes
    standing and lying photos (and panoramas) change shape less often, leaves no picture far
    apart in its light between two alike (D-139) and jolts the eye from light to dark less often
    (D-141): the eye tires of a frame that keeps changing. Unchanged unless that is fewer such
    joins."""
    n = len(scene)
    if n < 3:
        return scene
    shapes = [_shape(p) for p in scene]
    distance = {
        (i, j): apart(scene[i], scene[j])
        for i in range(n)
        for j in range(max(0, i - 2 * REACH - 2), min(n, i + 2 * REACH + 3))
    }
    far = {key: d > FAR_APART for key, d in distance.items()}

    jolt = {key: d > CONTRAST for key, d in distance.items()}

    def cost(order: list[int]) -> float:
        changes = sum(1 for i, j in pairwise(order) if shapes[i] != shapes[j])
        jolts = sum(1 for i, j in pairwise(order) if jolt[i, j])
        back = sum(
            1
            for i, j, k in zip(order, order[1:], order[2:], strict=False)
            if far[i, j] and far[j, k] and not far.get((i, k), True)
        )
        return changes + back + 0.5 * jolts

    order = list(range(n))
    best = cost(order)
    better = True
    while better:
        better = False
        for i in range(n):
            for j in range(max(0, i - REACH), min(n, i + REACH + 1)):
                if i == j:
                    continue
                moved = order[:i] + order[i + 1 :]
                moved.insert(j, order[i])
                if any(abs(place - index) > REACH for place, index in enumerate(moved)):
                    continue
                value = cost(moved)
                if value < best:
                    order, best, better = moved, value, True
    return [scene[i] for i in order]


# --- the camera ------------------------------------------------------------------------------


def level_of(photo: PlanPhoto) -> float:
    """Degrees to turn the photo by to level its horizon (D-134): 0 when it is not measured,
    looks level enough, is a panorama, or would lose a face (or its point of interest) to the
    edge."""
    if photo.horizon is None or photo.aspect >= PANORAMA:
        return 0.0
    turn = angle(photo.horizon)
    frame = photo.look.frame
    if not turn or not kept(turn, photo.aspect, [f.box for f in frame.faces], frame.point):
        return 0.0
    return round(turn, 2)


def camera(
    photo: PlanPhoto, index: int, seed: int = 0, level: float = 0.0
) -> tuple[Layout, tuple[Rect, Rect]]:
    """How the camera moves over a photo (levelled by `level` degrees first): its layout, and
    where it looks at the start and the end. The faces (or the region kept for them) stay in
    view at both ends."""
    aspect = photo.aspect
    point = photo.look.frame.point
    region = photo.look.frame.region
    if level:
        point = level_point(point, level, aspect)
        if region is not None:
            x, y, w, h = level_box(region, level, aspect)
            x0, y0 = max(0.0, x), max(0.0, y)
            region = (x0, y0, min(1.0, x + w) - x0, min(1.0, y + h) - y0)
    zoom_in = (index + seed) % 2 == 0
    if aspect < STANDING:
        whole: Rect = (0.0, 0.0, 1.0, 1.0)
        near = _around(point, 1 / STANDING_ZOOM, 1 / STANDING_ZOOM, region)
        return Layout.BLURRED, (whole, near) if zoom_in else (near, whole)
    if aspect >= PANORAMA:
        # Along a part of it, around what draws the eye, the way the eye reads (D-139).
        width = min(1.0, ASPECT / aspect)
        if region is not None:  # the faces stay in view all along
            return Layout.PAN, _glide(
                _around(point, width, 1.0, region), region, forward=True, share=PAN_TRAVEL
            )
        travel = min(1.0 - width, PAN_TRAVEL * width)
        x = min(max(point[0] - (width + travel) / 2, 0.0), 1.0 - width - travel)
        return Layout.PAN, ((x, 0.0, width, 1.0), (x + travel, 0.0, width, 1.0))
    # The largest frame of 16:9 in the photo, and a smaller one around the point of interest.
    if aspect >= ASPECT:
        base_w, base_h = ASPECT / aspect, 1.0
    else:
        base_w, base_h = 1.0, aspect / ASPECT
    zoom = ZOOM
    if region is not None:
        # Not so close that the faces no longer fit.
        fit = min(base_w / max(region[2], 1e-6), base_h / max(region[3], 1e-6))
        zoom = max(1.0, min(ZOOM, fit))
    wide = _around(point, base_w, base_h, region)
    if zoom < MIN_ZOOM:
        # No room to come closer without cutting the faces: travel along the photo instead,
        # as far as the faces allow.
        return Layout.FILL, _glide(wide, region, forward=zoom_in)
    close = _around(point, base_w / zoom, base_h / zoom, region)
    return Layout.FILL, (wide, close) if zoom_in else (close, wide)


def _glide(
    frame: Rect, region: Rect | None, *, forward: bool, share: float = GLIDE
) -> tuple[Rect, Rect]:
    """Two frames of the same size, `share` of a frame apart (or as far as there is room) along
    the longer free side of the photo, both holding the region. The same frame twice when there
    is no room."""
    x, y, w, h = frame
    rx, ry, rw, rh = region if region is not None else (x, y, w, h)
    # Along a side the region does not fit, it can not be held anyway: the whole side is free.
    lo_x, hi_x = (max(0.0, rx + rw - w), min(1.0 - w, rx)) if rw <= w else (0.0, 1.0 - w)
    lo_y, hi_y = (max(0.0, ry + rh - h), min(1.0 - h, ry)) if rh <= h else (0.0, 1.0 - h)
    room_x, room_y = max(0.0, hi_x - lo_x), max(0.0, hi_y - lo_y)
    if room_x <= 1e-6 and room_y <= 1e-6:
        return frame, frame
    if room_x >= room_y:
        travel = min(room_x, share * w)
        middle = min(max(x, lo_x + travel / 2), hi_x - travel / 2)
        a: Rect = (middle - travel / 2, y, w, h)
        b: Rect = (middle + travel / 2, y, w, h)
    else:
        travel = min(room_y, share * h)
        middle = min(max(y, lo_y + travel / 2), hi_y - travel / 2)
        a = (x, middle - travel / 2, w, h)
        b = (x, middle + travel / 2, w, h)
    return (a, b) if forward else (b, a)


def _around(point: tuple[float, float], width: float, height: float, region: Rect | None) -> Rect:
    """A frame of this size centred on the point as far as it can be, inside the photo, and
    holding the region when the region fits."""
    cx, cy = point
    if region is not None and region[2] <= width and region[3] <= height:
        # Move the centre just enough for the region to be inside.
        rx, ry, rw, rh = region
        cx = min(max(cx, rx + rw - width / 2), rx + width / 2)
        cy = min(max(cy, ry + rh - height / 2), ry + height / 2)
    x = min(max(cx - width / 2, 0.0), 1.0 - width)
    y = min(max(cy - height / 2, 0.0), 1.0 - height)
    return (x, y, width, height)


__all__ = [
    "AudioPart",
    "Clip",
    "Layout",
    "Piece",
    "PlanPhoto",
    "Shot",
    "Transition",
    "apart",
    "camera",
    "holds",
    "level_of",
    "places",
    "plan_album",
    "scenes",
    "series",
    "shot_of",
    "versions",
]
