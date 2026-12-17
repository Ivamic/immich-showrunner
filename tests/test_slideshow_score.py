# SPDX-License-Identifier: AGPL-3.0-or-later
"""Putting a slideshow to music: changes on the first beats of bars, the same number of bars for
the photos of a scene, transitions of whole beats, a new scene where the music begins a new part,
an end with the piece or at the end of a phrase, one piece a slideshow, and the same
loudness for every piece."""

import itertools
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any

import numpy as np
import pytest

from fake_immich import album_id, asset_id
from showrunner.artwork.quality import Quality
from showrunner.artwork.select import FrameLook
from showrunner.slideshow.music import MusicAnalysis
from showrunner.slideshow.photos import PhotoLook
from showrunner.slideshow.plan import (
    CALM_SECONDS,
    Clip,
    Piece,
    PlanPhoto,
    Shot,
    Transition,
    plan_album,
)
from showrunner.slideshow.score import (
    ENDING_FADE,
    FADE_OUT,
    MARKED,
    ON_BARS,
    PEAK_LIMIT,
    PHRASES,
    TARGET_LUFS,
    Track,
    bar_cuts,
    choose_tracks,
    fit_to_music,
    photos_for,
    phrase_cuts,
)


def analysis(
    seconds: float = 200.0,
    bpm: float = 120.0,
    *,
    start: float = 0.5,
    loudness: float = -20.0,
    meter: int = 4,
    sections: tuple[float, ...] | None = None,
    bars: bool = True,
    pulse: float = 1.0,
    sure: tuple[float, ...] = (),
) -> MusicAnalysis:
    period = 60 / bpm
    beats = tuple(float(start + i * period) for i in range(int((seconds - start) / period)))
    downbeats = beats[::meter] if bars else ()
    return MusicAnalysis(
        seconds=seconds,
        start=start,
        end=beats[-1] + period,
        loudness=loudness,
        true_peak=-3.0,
        tempo=bpm,
        beats=beats,
        downbeats=downbeats,
        meter=meter,
        sections=sections if sections is not None else tuple(d for d in downbeats[16::16]),
        energy=(-20.0,) * int(seconds),
        key="C",
        mode="major",
        mood="calm",
        pulse=pulse,
        sure=sure,
    )


def track(n: int, seconds: float = 200.0, **kw: Any) -> Track:
    return Track(f"t{n}", analysis(seconds, **kw), f"Piece {n} - Someone - CC BY 4.0", "calm")


def photo_of(n: int, scene: int = 0) -> PlanPhoto:
    frame = FrameLook(
        asset_id=str(asset_id(n)),
        at=0.0,
        quality=Quality(0.8, 0.8, 0.8, 0.5, 0.0, 1280, 0.7),
        faces=(),
        point=(0.5, 0.5),
        region=None,
        signature=tuple((n * 37 + i * 11) % 256 for i in range(12 * 12 * 3)),
    )
    look = PhotoLook(frame=frame, width=1280, height=960, given_side=1280, phash=n)
    taken = datetime(2024, 7, 1, 9) + timedelta(minutes=20 * n + 300 * scene)
    return PlanPhoto(asset_id(n), taken, look)


def clip(photos: int = 12, scenes: int = 2, *, credits: bool = True) -> Clip:
    items = [photo_of(n, (n - 1) * scenes // photos) for n in range(1, photos + 1)]
    (made,) = plan_album(album_id(1), "Trip", items, credits=credits)
    return made


def cut_times(made: Clip) -> list[float]:
    """Where each photo and the credits begin to show: the start of a dissolve into them, the
    middle of a fade through black."""
    return [cut_of(s) for s in made.shots[1:]]


def cut_of(shot: Shot) -> float:
    if shot.transition is Transition.FADE_BLACK:
        return shot.start + shot.transition_seconds / 2
    return shot.start


def on(times: list[float], grid: np.ndarray) -> bool:
    return all(np.abs(grid - t).min() < 1e-6 for t in times)


def grid(piece: Track) -> tuple[np.ndarray, np.ndarray]:
    """The beats and the first beats of bars of a piece, in slideshow time."""
    a = piece.analysis
    return np.array(a.beats) - a.start, np.array(a.downbeats) - a.start


def scenes(made: Clip) -> list[list[float]]:
    """For each scene, how long each of its photos stays (from cut to cut)."""
    cuts = cut_times(made)
    photos = [s for s in made.shots[1:] if s.kind == "photo"]
    result: dict[int, list[float]] = {}
    for shot, (a, b) in zip(photos, itertools.pairwise(cuts), strict=False):
        result.setdefault(shot.scene, []).append(b - a)
    return list(result.values())


def test_photos_change_on_the_first_beats_of_bars() -> None:
    piece = track(1)
    made = fit_to_music(clip(), piece)
    _, downbeats = grid(piece)
    assert on(cut_times(made), downbeats)
    for scene in scenes(made):
        assert all(2.5 - 1e-6 <= own <= 6.0 + 1e-6 for own in scene)


def test_the_photos_of_a_scene_stay_the_same_number_of_bars() -> None:
    made = fit_to_music(clip(photos=18, scenes=3), track(1))
    for scene in scenes(made):
        # Two bars of two seconds, nearest the four seconds a photo has in the cut list; the
        # last photo of a scene may take a bar more or less, towards a new part of the music.
        assert scene[:-1] == pytest.approx([4.0] * (len(scene) - 1))
        assert scene[-1] in (pytest.approx(2.0), pytest.approx(4.0), pytest.approx(6.0))


def test_transitions_begin_on_the_first_beat_and_last_whole_beats() -> None:
    piece = track(1, bpm=100)
    made = fit_to_music(clip(), piece)
    beats, downbeats = grid(piece)
    for shot in made.shots[1:]:
        assert on([cut_of(shot)], downbeats)
        assert on([shot.start, shot.start + shot.transition_seconds], beats), "whole beats"
        assert 0.6 - 1e-6 <= shot.transition_seconds <= 1.6 + 1e-6
        whole = shot.transition_seconds / 0.6
        assert whole == pytest.approx(round(whole))


def test_a_fade_through_black_is_black_on_the_first_beat() -> None:
    piece = track(1, bpm=100)  # beats of 0.6 s
    made = fit_to_music(clip(), piece)
    _, downbeats = grid(piece)
    fades = [s for s in made.shots[1:] if s.transition is Transition.FADE_BLACK]
    assert len(fades) >= 3, "into the first photo, the second scene and the credits"
    for shot in fades:
        assert on([shot.start + shot.transition_seconds / 2], downbeats)
        assert shot.transition_seconds == pytest.approx(1.2), "a beat out, a beat in"


def test_in_fast_music_a_dissolve_takes_two_beats_not_one_too_short() -> None:
    piece = track(1, bpm=140)  # beats of 0.43 s
    made = fit_to_music(clip(), piece)
    beats, _ = grid(piece)
    for shot in made.shots[1:]:
        assert on([shot.start + shot.transition_seconds], beats)
        assert shot.transition_seconds >= 0.6


def test_a_new_scene_begins_where_the_music_begins_a_new_part() -> None:
    # 120 a minute in four: bars of 2 s. The first scene ends at 28 s by its two bars a photo;
    # a new part at 30 s takes it there, a bar later.
    piece = track(1, sections=(30.5,))
    made = fit_to_music(clip(), piece)
    first_scene = [s for s in made.shots if s.kind == "photo" and s.scene == 1]
    following = made.shots[made.shots.index(first_scene[-1]) + 1]
    assert cut_of(following) == pytest.approx(30.0)


def test_a_bar_that_fits_neither_once_nor_twice_still_holds_a_photo() -> None:
    piece = track(1, bpm=85.714)  # bars of 2.8 s: once too short, twice too long for 3-5 s
    made = fit_to_music(clip(), piece)
    _, downbeats = grid(piece)
    assert on(cut_times(made), downbeats)
    for scene in scenes(made):
        assert scene[:-1] == pytest.approx([2.8] * (len(scene) - 1), abs=0.01)


def test_a_waltz_changes_on_its_first_beats() -> None:
    piece = track(1, bpm=150, meter=3)  # bars of 1.2 s: three of them a photo
    made = fit_to_music(clip(), piece)
    _, downbeats = grid(piece)
    assert on(cut_times(made), downbeats)
    # Three bars a photo, counted from the new parts (every 16 bars): a photo where the count
    # begins anew takes a bar more.
    held = [round(x, 1) for x in scenes(made)[0][:-1]]
    assert held.count(3.6) >= 3
    assert set(held) <= {3.6, 4.8}


def test_the_changes_are_counted_from_where_a_part_begins() -> None:
    # Two bars a photo; a new part at bar 13 (an odd one, counting from 0): the changes before
    # it fall on the bars a whole number of steps before it, not on those after the first cut.
    piece = track(1, sections=(26.5, 58.5))
    made = fit_to_music(clip(), piece)
    _, downbeats = grid(piece)
    bars = [int(np.abs(downbeats - c).argmin()) for c in cut_times(made)[1:-1]]
    assert all((b - 13) % 2 == 0 for b in bars if 3 < b < 29), bars


def test_when_the_bars_turn_twice_as_long_a_photo_stays_as_long_as_before() -> None:
    plain = analysis()  # bars of 2 s
    slow = tuple(b for b in plain.beats if b < 40) + tuple(
        40.5 + i * 1.0 for i in range(160)
    )  # from 40 s beats of 1 s: bars of 4 s
    a = analysis()
    piece = Track(
        "t1",
        replace(a, beats=slow, downbeats=slow[::4], sections=()),
        "Piece 1 - Someone - CC BY 4.0",
        "calm",
    )
    made = fit_to_music(clip(photos=20, scenes=1), piece)
    cuts = cut_times(made)
    held = np.diff(cuts[1:-1])
    late = [h for c, h in zip(cuts[1:-2], held, strict=True) if c > 44]
    assert late and all(h == pytest.approx(4.0) for h in late), "one bar of 4 s, not two"


def test_when_a_bar_is_too_long_the_photos_change_on_the_beats() -> None:
    piece = track(1, bpm=35)  # a nocturne: bars of 6.9 s, beats of 1.7 s
    made = fit_to_music(clip(), piece)
    beats, _ = grid(piece)
    assert on(cut_times(made), beats)
    for scene in scenes(made):
        assert scene[:-1] == pytest.approx([60 / 35 * 2] * (len(scene) - 1)), "two beats each"
    photos = [s for s in made.shots if s.kind == "photo"]
    assert all(s.transition_seconds == pytest.approx(1.0) for s in photos), "a beat is too long"


def test_music_without_a_steady_beat_follows_the_beats_the_model_is_sure_of() -> None:
    sure = (10.5, 13.6, 19.2, 22.0, 30.1, 34.5)
    piece = track(1, pulse=0.3, sure=sure)
    made = fit_to_music(clip(), piece)
    cuts = cut_times(made)
    heard = np.array(sure) - piece.analysis.start
    assert [c for c in cuts if on([c], heard)] == pytest.approx(list(heard)), "each of them"
    for shot in made.shots[1:]:
        if on([cut_of(shot)], heard):
            assert shot.transition_seconds == pytest.approx(1.0)
        else:
            assert shot.transition_seconds == pytest.approx(2.0), "long and soft"


def test_far_apart_beats_the_model_is_sure_of_share_the_time_between_them() -> None:
    piece = track(1, pulse=0.3, sure=(4.5, 16.5, 20.5))
    made = fit_to_music(clip(), piece)
    cuts = cut_times(made)
    assert cuts[:4] == pytest.approx([4.0, 10.0, 16.0, 20.0]), "one change in 12 s, not two"
    assert made.shots[2].transition_seconds == pytest.approx(2.0)


def test_a_piece_that_finds_its_beat_later_follows_each_part_its_own_way() -> None:
    plain = analysis()
    loose = (9.3, 15.7, 21.1)  # a beginning without a steady beat: three beats it is sure of
    piece = track(1, pulse=0.8, sure=loose + tuple(b for b in plain.beats if b > 30))
    made = fit_to_music(clip(photos=16), piece)
    _, downbeats = grid(piece)
    heard = np.array(loose) - piece.analysis.start
    cuts = cut_times(made)
    early = [c for c in cuts[1:] if c < 25]
    assert early and on(early, heard), "the beats it is sure of"
    assert on([c for c in cuts if c > 32], downbeats), "then the bars"


def test_a_short_stretch_without_a_steady_beat_changes_nothing() -> None:
    plain = analysis()
    sure = tuple(b for b in plain.beats if not 20 <= b <= 25)
    piece = track(1, pulse=0.95, sure=sure)
    made = fit_to_music(clip(), piece)
    _, downbeats = grid(piece)
    assert on(cut_times(made), downbeats)


def test_music_without_a_beat_is_not_followed() -> None:
    piece = track(1, pulse=0.3)
    made = fit_to_music(clip(), piece)
    beats, _ = grid(piece)
    cuts = cut_times(made)
    assert not any(np.abs(beats - c).min() < 1e-6 for c in cuts[1:-1]), "not on its beats"
    for scene in scenes(made):
        assert all(3.0 - 1e-6 <= own <= 5.0 + 1e-6 for own in scene), "the times of the cut list"
    photos = [s for s in made.shots if s.kind == "photo"]
    assert all(s.transition_seconds == pytest.approx(2.0) for s in photos), "long and soft"


def test_without_first_beats_of_bars_the_photos_change_on_the_beats() -> None:
    piece = track(1, bars=False)
    made = fit_to_music(clip(), piece)
    beats, _ = grid(piece)
    assert on(cut_times(made), beats)
    for scene in scenes(made):
        assert all(3.0 - 1e-6 <= own <= 5.0 + 1e-6 for own in scene)


def test_the_timeline_stays_whole() -> None:
    made = fit_to_music(clip(), track(1))
    assert made.shots[0].start == 0
    for before, after in zip(made.shots, made.shots[1:], strict=False):
        assert after.start == pytest.approx(
            before.start + before.seconds - after.transition_seconds
        )


def test_the_slideshow_ends_on_a_first_beat_of_a_bar_as_the_music_fades() -> None:
    piece = track(1)
    made = fit_to_music(clip(), piece)
    downbeats = np.array(piece.analysis.downbeats) - piece.analysis.start
    assert on([made.seconds], downbeats)
    credits = made.shots[-1]
    assert credits.kind == "credits"
    assert 3.0 <= credits.seconds <= 8.0
    (music,) = made.music
    assert music.at == 0 and music.at + music.seconds == pytest.approx(made.seconds)
    assert music.fade_out == pytest.approx(3.0)
    assert made.music_credits == ("Piece 1 - Someone - CC BY 4.0",)


def test_a_slideshow_planned_for_its_piece_ends_with_it() -> None:
    piece = track(1, 120)
    a = piece.analysis
    items = clip(photos=40, scenes=3)
    planned = plan_album(
        album_id(1),
        "Trip",
        [photo_of(n) for n in range(1, 41)],
        pieces=[Piece(piece.id, a.end - a.start)],
    )
    (made,) = [fit_to_music(c, piece) for c in planned]
    assert made.seconds == pytest.approx(a.end - a.start), "the credits end with the piece"
    (music,) = made.music
    assert music.fade_out == pytest.approx(ENDING_FADE), "the piece ends by itself"
    beats, _ = grid(piece)
    assert on(cut_times(made)[:-1], beats)
    assert len(items.photos) == 40


def test_each_clip_gets_the_piece_it_was_planned_for() -> None:
    from showrunner.sync.specials import music_in_turn

    pieces = [track(1, 60), track(2, 60)]
    parts = [replace(clip(), piece="t2"), replace(clip(), piece="t1"), clip()]
    used = [[m.track for m in part.music] for part in music_in_turn(parts, pieces)]
    assert used == [["t2"], ["t1"], []]


def test_every_piece_is_brought_to_the_same_loudness_without_clipping() -> None:
    quiet = Track("q", analysis(loudness=-30.0), "q", "calm")
    loud = Track("l", analysis(loudness=-10.0), "l", "calm")
    assert fit_to_music(clip(), loud).music[0].gain_db == pytest.approx(TARGET_LUFS + 10)
    # -30 LUFS would want +14 dB, but its peak at -3 dBTP allows only +2.
    assert fit_to_music(clip(), quiet).music[0].gain_db == pytest.approx(PEAK_LIMIT + 3)


def test_without_music_nothing_changes() -> None:
    made = clip()
    assert fit_to_music(made, None) == made


def test_without_credits_the_last_photo_lasts_to_the_end_of_the_phrase() -> None:
    piece = track(1)
    made = fit_to_music(clip(credits=False), piece)
    assert made.shots[-1].kind == "photo"
    downbeats = np.array(piece.analysis.downbeats) - piece.analysis.start
    assert on([made.seconds], downbeats)


def test_the_choice_of_pieces_is_steady_for_an_album_and_follows_the_mood() -> None:
    pieces = [Track(f"c{i}", analysis(), "", "calm") for i in range(5)] + [
        Track("u1", analysis(), "", "upbeat")
    ]
    first = choose_tracks(pieces, "calm", "album-1/0")
    assert [t.id for t in first] == [t.id for t in choose_tracks(pieces, "calm", "album-1/0")]
    assert all(t.mood == "calm" for t in first)
    assert {t.id for t in first} == {f"c{i}" for i in range(5)}
    assert [t.id for t in choose_tracks(pieces, "calm", "album-2/0")] != [t.id for t in first]
    assert next(t.id for t in choose_tracks(pieces, "solemn", "a")) in {t.id for t in pieces}


def test_the_music_is_kept_with_the_cut_list() -> None:
    made = fit_to_music(clip(), track(1))
    again = Clip.from_dict(made.to_dict())
    assert again.to_dict() == made.to_dict()
    assert again.version != clip().version


def test_a_wistful_piece_is_never_chosen_for_another_mood() -> None:
    pieces = [Track("sad", analysis(), "", "wistful"), Track("calm", analysis(), "", "calm")]
    assert [t.id for t in choose_tracks(pieces, "upbeat", "album")] == ["calm"]
    assert [t.id for t in choose_tracks(pieces, "wistful", "album")] == ["sad"]


# --- changes set in advance (D-126) ------------------------------------------------------------


def phrased(seconds: float = 120.0, where: int = 2) -> MusicAnalysis:
    """A piece at 120 BPM in 4/4 whose melody pauses on beat `where` of every second bar."""
    a = analysis(seconds)
    lulls = tuple(1.0 if i % 8 == where else 0.0 for i in range(len(a.beats)))
    return replace(a, lulls=lulls)


def test_between_phrases_the_photos_change_where_the_melody_pauses() -> None:
    a = phrased()
    cuts = phrase_cuts(a)
    beats = list(a.beats)
    assert len(cuts) > 10
    assert all(beats.index(t) % 8 == 2 for t in cuts), "on the third beat, every two bars"
    assert phrase_cuts(replace(a, lulls=())) == [], "without lulls, none"


def planned(track: Track, photos: int = 60, *, credits: bool = True) -> Clip:
    a = track.analysis
    holds = photos_for(track, credits)
    assert holds is not None
    items = [photo_of(n, (n - 1) // 10) for n in range(1, photos + 1)]
    (made,) = plan_album(
        album_id(1),
        "Trip",
        items,
        credits=credits,
        pieces=[Piece(track.id, a.end - a.start, holds)],
    )
    return fit_to_music(made, track)


def test_a_marked_piece_changes_on_its_marks_and_ends_with_them() -> None:
    a = analysis(90)
    marks = tuple(a.start + 4.0 + 4.3 * k for k in range(19))
    track = Track("m", a, "m", "calm", rule=MARKED, cuts=marks)
    made = planned(track)
    assert len(made.photos) == photos_for(track, True) == 18
    assert cut_times(made) == pytest.approx([t - a.start for t in marks])
    assert made.seconds == pytest.approx(a.end - a.start), "the credits end with the piece"
    assert made.music[0].fade_out == pytest.approx(ENDING_FADE)


def test_a_phrased_piece_changes_on_its_phrases() -> None:
    a = phrased()
    track = Track("p", a, "p", "calm", rule=PHRASES)
    made = planned(track)
    beats, _ = grid(track)
    assert on(cut_times(made), beats)
    assert [round((t + a.start - a.beats[0]) / 0.5) % 8 for t in cut_times(made)] == [2] * (
        len(made.photos) + 1
    )
    assert made.seconds == pytest.approx(a.end - a.start)


def test_fewer_photos_than_marks_end_at_a_phrase_on_their_marks() -> None:
    a = analysis(200)
    marks = tuple(a.start + 4.0 + 4.3 * k for k in range(44))
    track = Track("m", a, "m", "calm", rule=MARKED, cuts=marks)
    made = planned(track, photos=12)
    assert len(made.photos) == 12
    assert cut_times(made) == pytest.approx([t - a.start for t in marks[:13]])
    assert made.seconds < 80 and made.music[0].fade_out == pytest.approx(FADE_OUT)


def test_without_credits_the_last_marked_photo_lasts_to_the_end() -> None:
    a = analysis(90)
    marks = tuple(a.start + 4.0 + 4.3 * k for k in range(19))
    track = Track("m", a, "m", "calm", rule=MARKED, cuts=marks)
    made = planned(track, credits=False)
    assert made.shots[-1].kind == "photo"
    assert made.seconds == pytest.approx(a.end - a.start)


def test_on_the_bars_the_changes_are_laid_in_advance() -> None:
    assert Track("x", analysis(), "", "calm").rule == ON_BARS
    piece = track(1)
    cuts = bar_cuts(piece.analysis)
    _, bars = grid(piece)
    assert on([c for c in cuts if c <= bars[-1]], bars)  # past the last bar: on the cut list
    assert photos_for(piece, True) == len([c for c in cuts if c <= 199.5 - 3.0]) - 1
    assert photos_for(track(2, pulse=0.0), True) is None  # no beat: the photos keep their times


@pytest.mark.parametrize("bpm", [51.7, 93.8, 111.1])
def test_on_the_bars_a_slideshow_ends_with_its_piece(bpm: float) -> None:
    # A bar of 4.64 s (as Americana), 2.56 s, 2.16 s: seldom the four seconds a photo has.
    piece = track(1, 180.0, bpm=bpm)
    made = planned(piece)
    _, bars = grid(piece)
    assert made.seconds == pytest.approx(piece.analysis.end - piece.analysis.start)
    assert on(cut_times(made)[:-1], bars)
    assert made.music[0].fade_out == ENDING_FADE


@pytest.mark.parametrize("bpm", [51.7, 93.8, 111.1])
def test_at_a_calm_pace_photos_stay_longer_and_still_end_with_the_piece(bpm: float) -> None:
    piece = track(1, 180.0, bpm=bpm)
    a = piece.analysis
    quick, calm = photos_for(piece, True), photos_for(piece, True, CALM_SECONDS)
    assert quick is not None and calm is not None and calm <= quick
    items = [photo_of(n, (n - 1) // 10) for n in range(1, 61)]
    (made,) = plan_album(
        album_id(1), "Trip", items, pieces=[Piece(piece.id, a.end - a.start, calm)], pace=6.0
    )
    fitted = fit_to_music(made, piece)
    assert fitted.seconds == pytest.approx(a.end - a.start)
    _, bars = grid(piece)
    cuts = cut_times(fitted)
    assert on(cuts[:-1], bars)
    stays = np.diff(cuts[:-1])
    # Whole bars nearest six seconds: never the short photos of four, sometimes as many.
    assert stays.mean() > 4.5 and stays.min() >= 0.625 * CALM_SECONDS * 0.9
    if bpm > 100:
        assert calm < 0.85 * quick


def test_at_a_calm_pace_marked_changes_are_thinned() -> None:
    a = analysis(120)
    marks = tuple(a.start + 4.0 + 3.1 * k for k in range(36))
    piece = Track("m", a, "m", "calm", rule=MARKED, cuts=marks)
    quick, calm = photos_for(piece, True), photos_for(piece, True, CALM_SECONDS)
    assert quick is not None and calm is not None and calm <= quick / 2 + 1
    items = [photo_of(n, (n - 1) // 10) for n in range(1, 61)]
    (made,) = plan_album(
        album_id(1), "Trip", items, pieces=[Piece("m", a.end - a.start, calm)], pace=6.0
    )
    cuts = cut_times(fit_to_music(made, piece))
    marked = np.array(marks) - a.start
    assert on(cuts, marked)
    assert np.diff(cuts[:-1]).min() > 5.0, "the last into the credits"


def test_a_slideshow_never_runs_past_its_piece() -> None:
    # Too many photos for a piece without a beat: the last ones are left out.
    piece = track(1, 60.0, pulse=0.0)
    made = fit_to_music(clip(30, 3), piece)
    assert made.seconds <= piece.analysis.end - piece.analysis.start + 1e-6
    assert len(made.photos) < 30
    assert made.left_out >= 30 - len(made.photos)


def test_a_short_piece_with_more_scenes_than_photos() -> None:
    # Photos without vectors (not yet looked at by SigLIP 2) and a piece for fewer photos than
    # the album has scenes: some scenes give none.
    piece = track(1, 40.0)
    holds = photos_for(piece, True)
    assert holds is not None
    items = [photo_of(n, n) for n in range(1, 41)]
    (made,) = plan_album(album_id(1), "Trip", items, pieces=[Piece("t1", 39.5, holds)])
    assert made.photos  # each day one at least: more than the piece holds
    assert fit_to_music(made, piece).seconds == pytest.approx(39.5)
