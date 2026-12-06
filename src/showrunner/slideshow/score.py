# SPDX-License-Identifier: AGPL-3.0-or-later
"""Putting a slideshow to music: the photos change on the first beats of bars, the same number of
bars for every photo of a scene, a new scene better still where the music begins a new part, and
the slideshow ends where a phrase ends, with the music fading out under the credits.

The cut list made without music gives each photo the time it should have. Here each scene takes
the whole number of bars nearest the mean time of its photos (CUT_MIN to CUT_MAX seconds a photo),
and its last photo a bar more or less when that brings the next scene onto a new part. A change is
where the new photo begins to show, as that is where the eye sees it: a dissolve into it begins on
the first beat of the bar and lasts whole beats (about a second when one beat is longer than a
dissolve may be); a fade through black (into a new scene) is black on it, the old photo fading out
over whole beats before. When a bar is too long for a photo (a slow nocturne), the photos change
on the beats instead, a whole number of them. Where the music has no steady beat (PULSE_MIN of
the beats around, as a piece may begin without one and find it later), it is followed by the few
beats the model is sure of: a photo stays from one of them to another (CUT_MIN to LONE_MAX
seconds); where they are further apart, as few photos as fill the time between them share it
evenly, changing with a long soft dissolve (FREE_TRANSITION), so that no change sounds out of
time. Where the music has no beats left, the photos keep the times of the cut list; where it has no
first beats of bars left, a change goes to the beat nearest its time, as before. A slideshow
longer than its piece goes on with the next piece, the two crossing over at a first beat of a bar.
Every piece is brought to the same loudness (-16 LUFS), never above a true peak of -1 dBTP."""

from __future__ import annotations

import hashlib
import itertools
import math
from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np

from showrunner.slideshow.music import MusicAnalysis
from showrunner.slideshow.plan import (
    DISSOLVE_MIN,
    MAX_SECONDS,
    MIN_SECONDS,
    TITLE_SECONDS,
    AudioPart,
    Clip,
    Shot,
    Transition,
)

TARGET_LUFS = -16.0
PEAK_LIMIT = -1.0
MAX_GAIN = 12.0
FADE_IN = 1.0
FADE_OUT = 3.0
CROSSFADE = 4.0
CREDITS_MIN, CREDITS_MAX = 3.0, 8.0
"""How long the credits may last, so that the music ends at the end of a phrase."""
CUT_MIN, CUT_MAX = 2.5, 6.0
"""How long a photo may stay when it changes on the first beats of bars: wider than MIN_SECONDS
to MAX_SECONDS of the cut list, as a bar of 2.8 s fits neither once nor twice in those."""
BAR_SLACK = 0.1
"""Bars are not all of one length (the tempo moves): a photo may stay this share past CUT_MIN
or CUT_MAX."""
MAX_TRANSITION_BEATS = 4
MAX_TRANSITION = 1.6
"""A dissolve or a fade lasts whole beats, as near its time in the cut list as these allow, and
not shorter than the shortest dissolve of the cut list (DISSOLVE_MIN) when the beats allow."""
SHORTEST_BEAT = 0.25
"""Beats closer than this (where two pieces cross over) are no length for a transition."""
LONG_BEAT_TRANSITION = 1.0
"""A dissolve or a fade beginning on a beat longer than MAX_TRANSITION."""
FREE_TRANSITION = 2.0
"""A dissolve or a fade not on the beats: long and soft."""
PULSE_MIN = 0.5
"""Music whose beats the model is sure of less often than this has no steady beat: only the
beats it is sure of are followed."""
LONE_MAX = 8.0
"""How long a photo may wait for the next beat the model is sure of."""
RETEMPO = 0.35
"""Bars this much longer or shorter than before are a new tempo (often the beat heard twice as
slow or fast): the number of bars a photo stays is counted anew, and the phrases from there."""
LOCAL_WINDOW = 10.0
"""Whether the music has a steady beat is judged for each beat by the beats this near it."""
HEARD_WITHIN = 0.05
"""A beat the model is sure of this near a beat of the DBN confirms it."""
STRETCH_MIN = 8.0
"""A stretch with or without a steady beat shorter than this is taken as the music around it."""
LENGTH_MARGIN = 1.5
"""Music is laid for this much more than the cut list: whole bars may make it longer."""

LONE, BEAT, DOWNBEAT, SECTION = -1, 0, 1, 2
"""LONE: a beat the model is sure of in music without a steady beat."""
PENALTY = {LONE: 0.0, BEAT: 0.35, DOWNBEAT: 0.0, SECTION: -0.2}
"""How much worse than a first beat of a bar a cut is, in seconds of being late or early."""
SCENE_PENALTY = {LONE: 0.0, BEAT: 1.5, DOWNBEAT: 0.0, SECTION: -0.6}


@dataclass(frozen=True)
class Track:
    """A piece of music the slideshows may use."""

    id: str
    analysis: MusicAnalysis
    credit: str
    """One line: the title, who made it, the licence."""
    mood: str


@dataclass(frozen=True)
class _Mark:
    at: float
    strength: int


def choose_tracks(tracks: Sequence[Track], mood: str, key: str) -> list[Track]:
    """The pieces of a mood in the order a slideshow uses them: a different order for each `key`
    (an album and its seed), the same every time for the same key. Without a piece of that mood,
    piece but a wistful one (sad music is never chosen for an album on its own, D-100)."""
    fitting = [t for t in tracks if t.mood == mood]
    if not fitting:
        fitting = [t for t in tracks if t.mood != "wistful"] or list(tracks)

    def rank(track: Track) -> str:
        return hashlib.sha256(f"{key}/{track.id}".encode()).hexdigest()

    return sorted(fitting, key=rank)


def fit_to_music(clip: Clip, tracks: Sequence[Track]) -> Clip:
    """The clip retimed to the beats of `tracks` (used in turn as long as needed), with its music
    and its credits. Without tracks, the clip as it is."""
    if not tracks:
        return clip
    shots = list(clip.shots)
    photos = [i for i, s in enumerate(shots) if s.kind == "photo"]
    if not photos:
        return clip
    needed = clip.seconds * LENGTH_MARGIN + CREDITS_MAX + FADE_OUT
    parts, marks = _lay_music(tracks, needed)
    bars = [m for m in marks if m.strength >= DOWNBEAT]
    steady = [m for m in marks if m.strength >= BEAT]
    lone = [m for m in marks if m.strength == LONE]

    # Where each change happens: into the first photo, after each photo (into the next one or
    # into the credits).
    first = [m for m in bars if TITLE_SECONDS - 1 <= m.at <= TITLE_SECONDS + 2]
    cuts = [_snap(first or marks, TITLE_SECONDS, TITLE_SECONDS - 1, TITLE_SECONDS + 2, scene=True)]
    for _, group in itertools.groupby(photos, key=lambda i: shots[i].scene):
        scene = list(group)
        times = [shots[i].seconds - shots[i].transition_seconds for i in scene]
        grid, step, length = _step(bars, steady, cuts[-1], sum(times) / len(times))
        for position, own in enumerate(times):
            last = position == len(times) - 1
            now = _restep(grid, cuts[-1], step, length) if step else 0
            cut = _on_grid(grid, cuts[-1], now, last) if now else None
            if cut is None:
                cut = _off_grid(steady, lone, cuts[-1], own, last)
            cuts.append(cut)

    end = _ending(marks, cuts[-1], clip.credits)
    beats = np.array([m.at for m in marks])
    retimed = _retime(shots, photos, cuts, end, beats)
    music = _trim(parts, end)
    credits = tuple(dict.fromkeys(t.credit for t in tracks if any(p.track == t.id for p in music)))
    return replace(clip, shots=tuple(retimed), music=tuple(music), music_credits=credits)


def _lay_music(tracks: Sequence[Track], needed: float) -> tuple[list[AudioPart], list[_Mark]]:
    """The pieces one after another, crossing over, until `needed` seconds are covered, and the
    beats of the whole in slideshow time."""
    parts: list[AudioPart] = []
    marks: list[_Mark] = []
    at = 0.0
    index = 0
    while True:
        track = tracks[index % len(tracks)]
        a = track.analysis
        length = a.end - a.start
        offset = at - a.start  # slideshow time of a moment of the piece
        enough = at + length >= needed
        stop = a.end if enough or len(parts) >= 20 else _crossover(a)
        fade_in = FADE_IN if not parts else CROSSFADE
        parts.append(
            AudioPart(
                track=track.id,
                source_start=a.start,
                at=at,
                seconds=stop - a.start + (0.0 if enough else CROSSFADE / 2),
                fade_in=fade_in,
                fade_out=FADE_OUT if enough else CROSSFADE,
                gain_db=_gain(a),
            )
        )
        sections = set(a.sections)
        first = parts[-1].at + (CROSSFADE / 2 if len(parts) > 1 else 0.0)
        for beat, strength in _heard(a):
            when = beat + offset
            if when < first or beat > stop:
                continue
            if strength == DOWNBEAT:
                strength = SECTION if beat in sections else DOWNBEAT
            marks.append(_Mark(when, strength))
        if enough or len(parts) >= 20:
            return parts, marks
        # The next piece starts so that its sound begins in the middle of the crossover.
        at = stop + offset - CROSSFADE / 2
        index += 1


def _heard(a: MusicAnalysis) -> list[tuple[float, int]]:
    """The beats of a piece to follow, in order, each with its strength (SECTION is left to the
    caller): the beats and bars where the music has a steady beat, the beats the model is sure
    of where it has none (LONE)."""
    beats = np.array(a.beats)
    sure = np.array(a.sure)
    if not len(sure):
        # Found the classic way (all steady), or a model sure of no beat at all.
        steady = np.full(len(beats), a.pulse >= PULSE_MIN)
    else:
        heard = np.abs(beats[:, None] - sure[None, :]).min(axis=1) <= HEARD_WITHIN
        near = np.abs(beats[:, None] - beats[None, :]) <= LOCAL_WINDOW
        steady = near @ heard.astype(float) / near.sum(axis=1) >= PULSE_MIN
        steady = _smooth(beats, steady)
    downbeats = set(a.downbeats)
    found = [
        (float(b), DOWNBEAT if b in downbeats else BEAT)
        for b, keep in zip(beats, steady, strict=True)
        if keep
    ]
    # A beat the model is sure of belongs to the stretch of the beat before it.
    place = np.searchsorted(beats, sure, side="right") - 1
    found += [
        (float(s), LONE)
        for s, i in zip(sure, place, strict=True)
        if not len(beats) or not steady[max(i, 0)]
    ]
    return sorted(found)


def _smooth(beats: np.ndarray, steady: np.ndarray) -> np.ndarray:
    """Stretches shorter than STRETCH_MIN taken as the music around them: first those without a
    steady beat, then those with one."""
    steady = steady.copy()
    for kind in (False, True):
        edges = np.flatnonzero(np.diff(np.concatenate([[-1], steady.astype(np.int8), [-1]])))
        for a, b in itertools.pairwise(edges):
            if steady[a] != kind or (a == 0 and b == len(steady)):
                continue
            end = beats[b] if b < len(beats) else beats[-1]
            if end - beats[a] < STRETCH_MIN:
                steady[a:b] = not kind
    return steady


def _crossover(a: MusicAnalysis) -> float:
    """Where a piece gives way to the next: the start of its last part, or a first beat of a
    bar near its end."""
    late = [s for s in a.sections if s >= a.start + 0.6 * (a.end - a.start)]
    if late:
        return late[-1]
    near_end = [d for d in a.downbeats if d <= a.end - 2.0]
    return near_end[-1] if near_end else a.end - CROSSFADE


def _gain(a: MusicAnalysis) -> float:
    gain = TARGET_LUFS - a.loudness
    return min(gain, MAX_GAIN, PEAK_LIMIT - a.true_peak)


def _off_grid(
    steady: Sequence[_Mark], lone: Sequence[_Mark], at: float, own: float, last: bool
) -> float:
    """Where a photo shown at `at` gives way when it can not change on the bars: on a beat the
    model is sure of, where the music has no steady beat; on the beat nearest its time in the
    cut list; where there is neither, after as few photos as fill the time to the next mark."""
    low, high = at + CUT_MIN, at + LONE_MAX
    if any(low <= m.at <= high for m in lone):
        return _snap(lone, at + own, low, high, scene=last)
    if any(at + MIN_SECONDS <= m.at <= at + MAX_SECONDS for m in steady):
        return _snap(steady, at + own, at + MIN_SECONDS, at + MAX_SECONDS, scene=last)
    ahead = [m.at for m in itertools.chain(steady, lone) if m.at >= low]
    if not ahead:
        return _snap(steady, at + own, at + MIN_SECONDS, at + MAX_SECONDS, scene=last)
    gap = min(ahead) - at
    return at + gap / math.ceil(gap / LONE_MAX)


def _step(
    bars: Sequence[_Mark], beats: Sequence[_Mark], at: float, seconds: float
) -> tuple[Sequence[_Mark], int, float]:
    """What the photos of a scene beginning at `at` change on, every how many, and how long
    they are there: the whole number of bars nearest `seconds`, or of beats when no number of
    bars fits; 0 when the music has neither left there."""
    for grid in (bars, beats):
        length = _length_at(grid, at)
        if not length:
            continue
        fitting = [k for k in range(1, 17) if CUT_MIN <= k * length <= CUT_MAX]
        if fitting:
            return grid, min(fitting, key=lambda k: abs(k * length - seconds)), length
    return bars, 0, 0.0


def _length_at(grid: Sequence[_Mark], at: float) -> float:
    """How long the bars (or beats) of `grid` are from `at` on; 0 when fewer than two are."""
    ahead = [m.at for m in grid if m.at > at - 1e-6][:5]
    return float(np.median(np.diff(ahead))) if len(ahead) >= 2 else 0.0


def _restep(grid: Sequence[_Mark], at: float, step: int, length: float) -> int:
    """`step`, unless the bars have become much longer or shorter since the scene began (the
    beat heard twice as slow or fast): then as many as keep the photos about as long."""
    now = _length_at(grid, at)
    if not now or abs(now / length - 1) <= RETEMPO:
        return step
    fitting = [k for k in range(1, 17) if CUT_MIN <= k * now <= CUT_MAX]
    return min(fitting, key=lambda k: abs(k * now - step * length)) if fitting else step


def _anchor(grid: Sequence[_Mark], first: int) -> int | None:
    """Which mark of `grid` the changes are counted from, around mark `first`: in the stretch
    where the bars keep about one length, the next new part, else the last one, else the start
    of the stretch, as phrases begin there. None when the grid has too few marks."""
    times = np.array([m.at for m in grid])
    lengths = np.diff(times)
    if first >= len(lengths):
        return None
    reference = float(np.median(lengths[first : first + 3]))  # the bars from here on

    def same(i: int) -> bool:
        return bool(abs(lengths[i] / reference - 1) <= RETEMPO)

    low = first
    while low > 0 and same(low - 1):
        low -= 1
    high = first
    while high < len(lengths) and same(high):
        high += 1
    ahead = [i for i in range(first, high + 1) if grid[i].strength == SECTION]
    if ahead:
        return ahead[0]
    behind = [i for i in range(low, first) if grid[i].strength == SECTION]
    return behind[-1] if behind else low


def _on_grid(grid: Sequence[_Mark], at: float, step: int, last: bool) -> float | None:
    """The mark `step` bars (or beats) after `at`, counted from the part the music is in (see
    _anchor): when `at` is off that count, the counted mark nearest `step` on; for the last
    photo of a scene a new part when one is near. None when the music has no such mark."""
    first = int(np.searchsorted([m.at for m in grid], at + 1e-6, side="right"))
    shortest, longest = CUT_MIN * (1 - BAR_SLACK), CUT_MAX * (1 + BAR_SLACK)
    anchor = _anchor(grid, first)
    if anchor is not None:
        counted = [
            (abs(c - first + 1 - step), -c, grid[c])
            for c in range(first, min(len(grid), first + 2 * step + 1))
            if (c - anchor) % step == 0 and shortest <= grid[c].at - at <= longest
        ]
        if last:
            counted += [
                (-1, 0, grid[c])
                for c in range(first, min(len(grid), first + step + 2))
                if grid[c].strength == SECTION and shortest <= grid[c].at - at <= longest
            ]
        if counted:
            return min(counted, key=lambda option: option[:2])[2].at
    later = grid[first:]

    def after(count: int) -> _Mark | None:
        if count < 1 or count > len(later):
            return None
        mark = later[count - 1]
        if mark.at - at < shortest and count < len(later):
            mark = later[count]  # a short bar where two pieces cross over counts with the next
        return mark if shortest <= mark.at - at <= longest else None

    options = [step, step - 1, step + 1] if last else [step]
    found = [m for m in (after(k) for k in options) if m is not None]
    if not found:
        return None
    sections = [m for m in found if m.strength == SECTION]
    return (sections or found)[0].at


def _snap(marks: Sequence[_Mark], target: float, low: float, high: float, *, scene: bool) -> float:
    """The beat between `low` and `high` best for a change wanted at `target`."""
    penalty = SCENE_PENALTY if scene else PENALTY
    best: tuple[float, float] | None = None
    for mark in marks:
        if mark.at < low or mark.at > high:
            continue
        cost = abs(mark.at - target) + penalty[mark.strength]
        if best is None or cost < best[0]:
            best = (cost, mark.at)
    if best is None:
        return min(max(target, low), high)
    return best[1]


def _ending(marks: Sequence[_Mark], last_cut: float, credits: bool) -> float:
    """Where the slideshow and its music end: the end of a phrase after the credits (or after
    the last photo), the music fading out over FADE_OUT before it."""
    low, high = last_cut + CREDITS_MIN + 1.0, last_cut + CREDITS_MAX
    if not credits:
        low, high = last_cut + 1.0, last_cut + 4.0
    downbeats = [m for m in marks if m.strength >= DOWNBEAT and low <= m.at <= high]
    if not downbeats:
        return low + (high - low) / 2
    # The end of a phrase: prefer a new part, then the earliest first beat of a bar.
    sections = [m for m in downbeats if m.strength == SECTION]
    return (sections or downbeats)[0].at


def _retime(
    shots: list[Shot], photos: list[int], cuts: list[float], end: float, beats: np.ndarray
) -> list[Shot]:
    """The shots placed between the cuts: a dissolve into a shot begins on its cut; a fade
    through black is black on its cut, the new shot coming out of it there. The shot before
    stays until the transition ends."""
    at = [
        0.0 if s.kind == "title" else cuts[photos.index(i)] if s.kind == "photo" else cuts[-1]
        for i, s in enumerate(shots)
    ]
    starts: list[float] = []
    transitions: list[float] = []
    for shot, cut in zip(shots, at, strict=True):
        if shot.kind == "title":
            transition, lead = shot.transition_seconds, 0.0
        elif shot.transition is Transition.FADE_BLACK:
            lead = _fade_half(beats, cut, shot.transition_seconds / 2)
            transition = 2 * lead
        else:
            transition, lead = _transition(beats, cut, shot.transition_seconds), 0.0
        starts.append(cut - lead)
        transitions.append(transition)
    result: list[Shot] = []
    for i, shot in enumerate(shots):
        stop = starts[i + 1] + transitions[i + 1] if i + 1 < len(shots) else end
        result.append(
            replace(
                shot,
                start=starts[i],
                seconds=stop - starts[i],
                transition_seconds=transitions[i],
            )
        )
    return result


def _transition(beats: np.ndarray, cut: float, wanted: float) -> float:
    """How long the transition beginning at `cut` lasts: whole beats, as near `wanted` as they
    allow; about a second when a beat is longer; long and soft when the cut is not on a beat."""
    if wanted <= 0:
        return wanted
    index = int(np.searchsorted(beats, cut - 1e-6))
    if index >= len(beats) or abs(beats[index] - cut) > 1e-6:
        return max(wanted, FREE_TRANSITION)
    lengths = [
        float(beats[index + n]) - cut
        for n in range(1, MAX_TRANSITION_BEATS + 1)
        if index + n < len(beats) and SHORTEST_BEAT <= beats[index + n] - cut <= MAX_TRANSITION
    ]
    if not lengths:
        return LONG_BEAT_TRANSITION
    long_enough = [length for length in lengths if length >= DISSOLVE_MIN - 1e-6]
    return min(long_enough or lengths, key=lambda length: abs(length - wanted))


def _fade_half(beats: np.ndarray, cut: float, wanted: float) -> float:
    """How long each half of a fade through black black at `cut` lasts: whole beats before it,
    as near `wanted` as they allow; half a LONG_BEAT_TRANSITION when a beat is longer; half a
    FREE_TRANSITION when the cut is not on a beat."""
    if wanted <= 0:
        return wanted
    index = int(np.searchsorted(beats, cut - 1e-6))
    if index >= len(beats) or abs(beats[index] - cut) > 1e-6:
        return max(wanted, FREE_TRANSITION / 2)
    lengths = [
        cut - float(beats[index - n])
        for n in range(1, MAX_TRANSITION_BEATS + 1)
        if index - n >= 0 and SHORTEST_BEAT <= cut - beats[index - n] <= MAX_TRANSITION / 2
    ]
    if not lengths:
        return LONG_BEAT_TRANSITION / 2
    long_enough = [length for length in lengths if length >= DISSOLVE_MIN / 2 - 1e-6]
    return min(long_enough or lengths, key=lambda length: abs(length - wanted))


def _trim(parts: list[AudioPart], end: float) -> list[AudioPart]:
    """The music up to the end of the slideshow, fading out before it."""
    kept: list[AudioPart] = []
    for part in parts:
        if part.at >= end:
            break
        if part.at + part.seconds >= end:
            part = replace(part, seconds=end - part.at, fade_out=FADE_OUT)
        kept.append(part)
    return kept


__all__ = ["Track", "choose_tracks", "fit_to_music"]
