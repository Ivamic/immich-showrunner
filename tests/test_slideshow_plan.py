# SPDX-License-Identifier: AGPL-3.0-or-later
"""The cut list of a slideshow: scenes, near copies and junk left out, a year in parts of at most
the length of its music, a timeline without gaps, and a camera that keeps the faces in view."""

import itertools
import random
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

import numpy as np
import pytest

from fake_immich import album_id, asset_id
from showrunner.artwork.faces import Face
from showrunner.artwork.quality import Quality
from showrunner.artwork.select import FrameLook
from showrunner.model.naming import WHOLE_ALBUM
from showrunner.slideshow.content import prompts, shares
from showrunner.slideshow.photos import PhotoLook
from showrunner.slideshow.plan import (
    ASPECT,
    CALM_SECONDS,
    DISSOLVE_MAX,
    DISSOLVE_MIN,
    FAR_APART,
    MEANING,
    NO_MUSIC_SECONDS,
    PAN_TRAVEL,
    PHOTO_SECONDS,
    REACH,
    Clip,
    Layout,
    Piece,
    PlanPhoto,
    Transition,
    _dissolve,
    _redated,
    _regroup,
    apart,
    camera,
    holds,
    pace_of,
    places,
    plan_album,
    scenes,
    series,
    shot_of,
    versions,
)

START = datetime(2024, 7, 1, 9, 0)
ALBUM = album_id(1)


def look(
    n: int,
    *,
    size: tuple[int, int] = (1280, 960),
    score: float = 0.7,
    faces: tuple[Face, ...] = (),
    point: tuple[float, float] = (0.5, 0.5),
    region: tuple[float, float, float, float] | None = None,
    phash: int | None = None,
) -> PhotoLook:
    rng = random.Random(n)
    frame = FrameLook(
        asset_id=str(asset_id(n)),
        at=0.0,
        quality=Quality(0.8, 0.8, 0.8, 0.5, 0.0, max(size), score),
        faces=faces,
        point=point,
        region=region,
        signature=tuple(rng.randrange(256) for _ in range(12 * 12 * 3)),
    )
    return PhotoLook(
        frame=frame,
        width=size[0],
        height=size[1],
        given_side=max(size),
        phash=phash if phash is not None else rng.getrandbits(63),
    )


def vector(seed: int) -> np.ndarray:
    """An embedding near one of the words of photos (never junk), unlike its neighbours."""
    rng = np.random.default_rng(seed)
    photo_words = prompts().vectors[[g == "photo" for g in prompts().groups]]
    noise = 0.01 * rng.standard_normal(512).astype(np.float32)
    v: np.ndarray = photo_words[seed % len(photo_words)] + noise
    return v / float(np.linalg.norm(v))


def photo(
    n: int,
    minutes: float,
    *,
    where: tuple[float, float] | None = None,
    embedding: np.ndarray | None = None,
    **kw: object,
) -> PlanPhoto:
    return PlanPhoto(
        asset_id=asset_id(n),
        taken=START + timedelta(minutes=minutes),
        look=look(n, **kw),  # type: ignore[arg-type]
        latitude=where[0] if where else None,
        longitude=where[1] if where else None,
        embedding=vector(n) if embedding is None else embedding,
    )


def day(first: int, count: int, start_minutes: float = 0, step: float = 20) -> list[PlanPhoto]:
    return [photo(first + i, start_minutes + i * step) for i in range(count)]


# --- scenes and choice ---------------------------------------------------------------------


def test_scenes_are_cut_by_pauses_and_by_moves() -> None:
    photos = [
        photo(1, 0, where=(43.70, 7.26)),
        photo(2, 30, where=(43.71, 7.27)),  # a kilometre further, half an hour later
        photo(3, 60, where=(45.83, 6.86)),  # 250 km: another place
        photo(4, 90),  # no GPS: only time counts
        photo(5, 90 + 181),  # three hours later
    ]
    cut = scenes(photos)
    assert [[p.asset_id for p in s] for s in cut] == [
        [asset_id(1), asset_id(2)],
        [asset_id(3), asset_id(4)],
        [asset_id(5)],
    ]


def test_a_series_of_near_copies_becomes_its_best_photo() -> None:
    same = vector(100)
    burst = [
        photo(1, 0, embedding=same, score=0.5),
        photo(2, 0.1, embedding=same, score=0.9),
        photo(3, 0.2, embedding=same, score=0.6),
    ]
    others = day(10, 6, start_minutes=1)
    (clip,) = plan_album(ALBUM, "Trip", burst + others)
    assert asset_id(2) in clip.photos
    assert asset_id(1) not in clip.photos and asset_id(3) not in clip.photos
    assert clip.left_out == 2


def test_without_embeddings_near_copies_are_told_by_hash_and_colour() -> None:
    a = photo(1, 0, phash=0b1011 << 40, score=0.4)
    b = PlanPhoto(
        asset_id=asset_id(2),
        taken=START + timedelta(seconds=5),
        look=PhotoLook(
            frame=FrameLook(**{**a.look.frame.__dict__, "asset_id": str(asset_id(2))}),
            width=1280,
            height=960,
            given_side=1280,
            phash=(0b1011 << 40) ^ 0b111,  # three bits apart
        ),
    )
    a = PlanPhoto(a.asset_id, a.taken, a.look)  # no embedding either
    others = [PlanPhoto(p.asset_id, p.taken, p.look) for p in day(10, 6, start_minutes=1)]
    (clip,) = plan_album(ALBUM, "Trip", [a, b, *others])
    assert (asset_id(1) in clip.photos) != (asset_id(2) in clip.photos)


def test_screenshots_and_documents_are_left_out() -> None:
    words = prompts()
    screenshot = words.vectors[words.texts.index("a screenshot of a phone screen")]
    assert shares(screenshot)["junk"] > 0.9
    photos = [*day(1, 6), photo(50, 3, embedding=screenshot)]
    (clip,) = plan_album(ALBUM, "Trip", photos)
    assert asset_id(50) not in clip.photos
    assert len(clip.photos) == 6


def alike(base: np.ndarray, likeness: float, seed: int) -> np.ndarray:
    """A vector with the given cosine similarity to `base`."""
    rng = np.random.default_rng(seed)
    noise = np.asarray(rng.standard_normal(base.shape[0]), dtype=np.float32)
    noise -= float(noise @ base) * base
    noise /= float(np.linalg.norm(noise))
    v: np.ndarray = likeness * base + (1 - likeness**2) ** 0.5 * noise
    return v


def test_a_photo_with_a_face_is_never_junk() -> None:
    words = prompts()
    screenshot = words.vectors[words.texts.index("a screenshot of a phone screen")]
    face = Face((0.4, 0.2, 0.1, 0.1), 0.9)
    photos = [
        photo(1, 0, embedding=screenshot),
        photo(2, 30, embedding=screenshot, faces=(face,)),
        *day(10, 6, start_minutes=60),
    ]
    (clip,) = plan_album(ALBUM, "Trip", photos)
    assert asset_id(1) not in clip.photos, "a screenshot"
    assert asset_id(2) in clip.photos, "someone posing by a sign"


def test_a_step_closer_within_a_minute_is_a_copy_later_it_is_not() -> None:
    from showrunner.slideshow.plan import series

    base = vector(400)
    closer = alike(base, 0.88, 1)  # a step closer: alike, not as much as a copy
    within = [photo(800, 0, embedding=base), photo(801, 0.5, embedding=closer)]
    assert [len(r) for r in series(within)] == [2]
    later = [photo(810, 0, embedding=base), photo(811, 1.5, embedding=closer)]
    assert [len(r) for r in series(later)] == [1, 1], "after a minute only a close copy"


def siglip(seed: int) -> np.ndarray:
    """A made-up SigLIP 2 vector, unlike the others."""
    v = np.random.default_rng(seed).standard_normal(768).astype(np.float32)
    return v / float(np.linalg.norm(v))


def shot(n: int, at: timedelta, name: str, vec: np.ndarray, **kw: Any) -> PlanPhoto:
    p = photo(n, at.total_seconds() / 60, **kw)
    return replace(p, shot=shot_of(name), vector=vec)


def test_the_number_of_a_file_is_its_shot() -> None:
    assert shot_of("IMG_6738.JPG") == "IMG_6738"
    assert shot_of("IMG_6738_01.jpg") == "IMG_6738"
    assert shot_of("img_6738_stitch_2.jpg") == "IMG_6738"
    assert shot_of("IMG_8441.CR2") == "IMG_8441"
    assert shot_of("DSC01234.ARW") == "DSC01234"
    assert shot_of("holiday.jpg") == ""


def test_the_files_of_one_shot_are_one_photo() -> None:
    raw = siglip(1)
    files = [
        shot(1, timedelta(0), "IMG_8174.CR2", raw, score=0.6),
        shot(2, timedelta(0), "IMG_8174.JPG", alike(raw, 0.98, 2), score=0.8),
        # a crop of it, far less alike: still the same shot (D-135)
        shot(3, timedelta(0), "IMG_8174_0012.jpg", alike(raw, 0.78, 3), score=0.7),
    ]
    assert [len(v) for v in versions(files)] == [3]
    others = day(10, 6, start_minutes=1)
    (clip,) = plan_album(ALBUM, "Trip", files + others)
    shown = [i for i in (asset_id(1), asset_id(2), asset_id(3)) if i in clip.photos]
    assert shown == [asset_id(2)], "the best of the shot"


def test_an_edit_saved_at_another_time_is_one_shot_shown_at_its_time() -> None:
    v = siglip(11)
    original = shot(1, timedelta(0), "IMG_5727.JPG", v, score=0.5)
    edit = shot(2, timedelta(days=13, hours=9), "IMG_5727.JPG", alike(v, 0.93, 12), score=0.9)
    others = day(10, 6, start_minutes=1)
    (clip,) = plan_album(ALBUM, "Trip", [original, edit, *others])
    assert asset_id(2) in clip.photos and asset_id(1) not in clip.photos, "the better file"
    order = [s.asset_id for s in clip.shots if s.kind == "photo"]
    assert order.index(asset_id(2)) < order.index(asset_id(11)), "at the time it was taken"
    assert clip.last == others[-1].taken


@pytest.mark.parametrize("hours", [-2, 2, 24 * 40])
def test_a_copy_in_another_time_zone_is_one_shot(hours: int) -> None:
    v = siglip(13)
    files = [
        shot(1, timedelta(hours=100), "IMG_8515.JPG", v),
        shot(2, timedelta(hours=100 + hours), "IMG_8515.JPG", alike(v, 0.999, 14)),
    ]
    (clip,) = plan_album(ALBUM, "Trip", files + day(10, 6, start_minutes=1))
    assert sum(1 for i in (asset_id(1), asset_id(2)) if i in clip.photos) == 1


def test_files_with_one_number_at_other_times_stay_apart_unless_very_alike() -> None:
    v = siglip(15)
    files = [
        shot(1, timedelta(0), "IMG_0042.JPG", v),
        shot(2, timedelta(days=400), "IMG_0042.JPG", alike(v, 0.85, 16)),  # the counter came round
        shot(3, timedelta(0), "IMG_20190708_173320.jpg", siglip(17)),
        shot(4, timedelta(minutes=47), "IMG_20190708_182037.jpg", alike(siglip(17), 0.95, 18)),
    ]
    dated = {p.asset_id: p.taken for p in _redated(files)}
    assert dated == {p.asset_id: p.taken for p in files}, "another photo; a date is no number"


def test_a_stitched_panorama_stands_for_its_shot() -> None:
    frame = siglip(5)
    files = [
        shot(1, timedelta(0), "IMG_7888.JPG", frame, score=0.9),
        shot(
            2,
            timedelta(0),
            "IMG_7888_stitch.jpg",
            alike(frame, 0.86, 6),
            score=0.5,
            size=(4848, 1080),
        ),
    ]
    (one,) = versions(files)
    assert max(one, key=lambda p: (p.wide >= 2.2, p.look.score)).asset_id == asset_id(2)
    (clip,) = plan_album(ALBUM, "Trip", files + day(10, 6, start_minutes=1))
    assert asset_id(2) in clip.photos and asset_id(1) not in clip.photos


def test_files_with_one_number_are_not_one_shot_at_another_time_or_unlike() -> None:
    v = siglip(7)
    later = [
        shot(1, timedelta(0), "IMG_0001.JPG", v),
        shot(2, timedelta(hours=3), "IMG_0001.JPG", v),
    ]
    assert [len(x) for x in versions(later)] == [1, 1], "another camera, another day"
    unlike = [
        shot(3, timedelta(0), "IMG_0001.JPG", v),
        shot(4, timedelta(0), "IMG_0001.JPG", siglip(8)),
    ]
    assert [len(x) for x in versions(unlike)] == [1, 1], "two cameras in the same second"
    nameless = [shot(5, timedelta(0), "a.jpg", v), shot(6, timedelta(0), "b.jpg", v)]
    assert [len(x) for x in versions(nameless)] == [1, 1]


def test_with_vectors_neighbours_are_one_when_alike_or_quick_and_fairly_alike() -> None:
    base = siglip(20)
    alike_far = [
        shot(1, timedelta(0), "A1.jpg", base),
        shot(2, timedelta(seconds=40), "A2.jpg", alike(base, 0.95, 1)),
    ]
    assert [len(r) for r in series(alike_far)] == [2], "0.95: the same"
    fairly = alike(base, 0.9, 2)
    quick = [shot(3, timedelta(0), "B1.jpg", base), shot(4, timedelta(seconds=3), "B2.jpg", fairly)]
    assert [len(r) for r in series(quick)] == [2], "0.90 three seconds later: the same"
    slow = [shot(5, timedelta(0), "C1.jpg", base), shot(6, timedelta(seconds=20), "C2.jpg", fairly)]
    assert [len(r) for r in series(slow)] == [1, 1], "0.90 twenty seconds later: two photos"
    # Without a vector on one of them, the CLIP embeddings tell, as before.
    mixed = [
        replace(slow[0], embedding=vector(30)),
        replace(slow[1], vector=None, embedding=vector(30)),
    ]
    assert [len(r) for r in series(mixed)] == [2]


def unit(seed: int) -> np.ndarray:
    """A photo unlike any other, still a photo (near the words of photos, never junk)."""
    return alike(vector(seed), 0.7, seed)


def test_the_photos_chosen_in_a_scene_are_unlike_each_other() -> None:
    base = vector(500)
    # The two best are nearly the same view, three minutes apart (no series): one is enough.
    twins = [
        photo(1, 0, embedding=base, score=0.95),
        photo(2, 3, embedding=alike(base, 0.95, 2), score=0.94),
    ]
    rest = [photo(10 + i, 10 + i * 0.5, embedding=unit(i), score=0.3) for i in range(400)]
    (first, *_) = plan_album(ALBUM, "Trip", twins + rest)
    assert asset_id(1) in first.photos and asset_id(2) not in first.photos


def test_photos_alike_on_average_are_one_place() -> None:
    beach, street = siglip(1), siglip(2)
    vectors = np.array(
        [alike(beach, 0.95, 10 + i) for i in range(4)]
        + [alike(street, 0.95, 20 + i) for i in range(3)]
        + [siglip(3)]
    )
    labels = places(vectors @ vectors.T)
    assert len(set(labels[:4])) == 1 and len(set(labels[4:7])) == 1
    assert len(set(labels)) == 3, "two places and a photo of its own"


def test_a_busy_day_takes_one_or_two_of_a_beach_and_the_rest_elsewhere() -> None:
    sea = siglip(9999)
    others = [
        replace(photo(i, i * 0.5), vector=siglip(i)) for i in range(1, 121)
    ]  # a day of many places
    beach = [
        replace(photo(1000 + i, 400 + i * 3, score=0.9), vector=alike(sea, 0.95, 1000 + i))
        for i in range(20)
    ]  # better as pictures than the rest, all of one beach
    clips = plan_album(ALBUM, "Trip", others + beach)
    assert shown_in(clips, others) + shown_in(clips, beach) == holds(NO_MUSIC_SECONDS, True)
    assert 1 <= shown_in(clips, beach) <= 2
    plain = [replace(p, vector=None) for p in others + beach]
    assert shown_in(plan_album(ALBUM, "Trip", plain), beach) > 2, "without vectors, as before"


def test_an_edit_in_immich_is_in_the_cut_list_and_makes_it_again() -> None:
    photos = [photo(i, i * 5, score=0.3 + i / 100) for i in range(1, 11)]
    (before,) = plan_album(ALBUM, "Trip", photos)
    assert all("edit" not in s.to_dict() for s in before.shots), "unedited lists stay as they were"
    edited = [replace(p, edit="turned") if p.asset_id == asset_id(3) else p for p in photos]
    (after,) = plan_album(ALBUM, "Trip", edited)
    (shot,) = (s for s in after.shots if s.asset_id == asset_id(3))
    assert shot.edit == "turned"
    assert after.version != before.version, "drawn again"
    assert Clip.from_dict(after.to_dict()).to_dict() == after.to_dict()
    traced = {t["id"]: t["edit"] for t in after.trace}
    assert traced[str(asset_id(3))] == "turned" and traced[str(asset_id(4))] is None


def test_a_year_with_too_few_photos_gets_no_slideshow() -> None:
    assert plan_album(ALBUM, "Trip", day(1, 5)) == []


def test_all_the_photos_left_are_shown_when_the_slideshow_holds_them() -> None:
    photos = [photo(i, i * 5, score=0.3 + i / 100) for i in range(1, 21)]
    (clip,) = plan_album(ALBUM, "Trip", photos)
    assert clip.photos == [asset_id(i) for i in range(1, 21)], "all, in the order of taking"


def shown_in(clips: list[Clip], photos: list[PlanPhoto]) -> int:
    ids = {a for c in clips for a in c.photos}
    return sum(1 for p in photos if p.asset_id in ids)


HOLDS = holds(NO_MUSIC_SECONDS, True)


def test_a_slideshow_for_each_150_photos_a_busy_day_more_but_not_all() -> None:
    busy = [photo(i, i * 0.5, embedding=unit(i)) for i in range(1, 601)]
    quiet = [photo(2000 + i, 24 * 60 + i * 20) for i in range(8)]
    clips = plan_album(ALBUM, "Party", busy + quiet)
    assert len(clips) == 5, "608 photos left: five slideshows (D-131)"
    assert [len(c.photos) for c in clips] == [HOLDS] * 5, "each as many as it holds"
    assert shown_in(clips, quiet) == 8, "a day of a few gives them all"
    assert sum(c.report["days"][0].get("scene", 0) for c in clips) == 600 - 5 * HOLDS + 8


def test_the_share_of_a_day_goes_to_each_of_its_scenes_by_their_size() -> None:
    morning = [photo(i, i, embedding=unit(i)) for i in range(1, 121)]
    evening = [photo(1000 + i, 10 * 60 + i, embedding=unit(1000 + i)) for i in range(20)]
    (clip,) = plan_album(ALBUM, "Day", morning + evening)
    from_morning, from_evening = shown_in([clip], morning), shown_in([clip], evening)
    assert from_morning + from_evening == HOLDS
    assert 6 <= from_evening <= 10 and from_morning > from_evening


# --- the year in parts ------------------------------------------------------------------------


def test_a_long_year_is_cut_into_parts_each_as_long_as_its_music() -> None:
    photos: list[PlanPhoto] = []
    for d in range(20):  # twenty days of ten photos: two slideshows
        photos += day(1000 + d * 10, 10, start_minutes=d * 24 * 60)
    clips = plan_album(ALBUM, "Summer", photos)
    assert [c.part for c in clips] == [1, 2]
    for clip in clips:
        assert clip.seconds == pytest.approx(NO_MUSIC_SECONDS, abs=0.5), clip.seconds
    shown = [p for c in clips for p in c.photos]
    assert len(shown) == len(set(shown)), "each photo in one part"
    assert clips[0].last < clips[1].first, "parts follow each other in time"


def test_parts_are_cut_between_days_where_they_can_be() -> None:
    photos: list[PlanPhoto] = []
    for d in range(8):  # eight days of a trip
        photos += [photo(10000 * (d + 1) + i, d * 24 * 60 + i * 5) for i in range(40)]
    clips = plan_album(ALBUM, "Trip", photos)
    assert len(clips) == 3
    days_of = [{p.taken.date() for p in photos if p.asset_id in set(c.photos)} for c in clips]
    for a, b in itertools.pairwise(days_of):
        assert not a & b, "a day in one part only"


def test_a_busy_day_is_cut_at_its_longest_pause() -> None:
    # A wedding: the ceremony, an hour's pause, the dinner; no pause long enough for a scene.
    ceremony = [photo(i, i * 0.6, embedding=unit(i)) for i in range(150)]
    dinner = [
        photo(1000 + i, 150 * 0.6 + 60 + i * 0.6, embedding=unit(1000 + i)) for i in range(250)
    ]
    clips = plan_album(ALBUM, "Wedding", ceremony + dinner)
    assert len(clips) == 3
    ends = [c.photos[-1] for c in clips]
    shown = [p.asset_id for p in ceremony if p.asset_id in {a for c in clips for a in c.photos}]
    assert shown[-1] in ends, "a part ends where the ceremony ends"


def test_a_long_season_has_a_slideshow_for_each_150_photos_every_day_keeps_its_place() -> None:
    photos: list[PlanPhoto] = []
    for d in range(100):  # a hundred busy days
        photos += [photo(100000 + d * 100 + i, d * 24 * 60 + i * 5) for i in range(60)]
    clips = plan_album(ALBUM, "Year", photos)
    assert len(clips) == 40
    days_shown = {
        p.taken.date() for p in photos if p.asset_id in {a for c in clips for a in c.photos}
    }
    assert len(days_shown) == 100, "every day still has its place"


def test_each_slideshow_takes_the_next_piece_and_as_many_photos_as_it_holds() -> None:
    photos = [photo(i, i * 5) for i in range(1, 301)]
    pieces = [Piece("long", 200.0), Piece("short", 100.0)]
    clips = plan_album(ALBUM, "Trip", photos, pieces=pieces)
    assert [c.piece for c in clips] == ["long", "short"]
    assert [len(c.photos) for c in clips] == [holds(200.0, True), holds(100.0, True)]
    assert [round(c.seconds) for c in clips] == [200, 100], "they fill their music"


def test_a_few_photos_take_the_longest_piece_they_fill_or_end_early() -> None:
    photos = [photo(i, i * 5) for i in range(1, 31)]
    pieces = [Piece("long", 300.0), Piece("short", 100.0), Piece("middle", 130.0)]
    (clip,) = plan_album(ALBUM, "Trip", photos, pieces=pieces)
    assert clip.piece == "middle" and len(clip.photos) == holds(130.0, True)
    (alone,) = plan_album(ALBUM, "Trip", photos, pieces=[Piece("long", 300.0)])
    assert alone.piece == "long" and len(alone.photos) == 30
    assert alone.seconds < 200, "not stretched: the piece ends early, at a phrase (D-130)"


def test_the_years_go_on_with_the_next_piece() -> None:
    photos = [photo(i + 1000 * y, y * 365 * 24 * 60 + i * 5) for y in range(3) for i in range(60)]
    pieces = [Piece("a", 100.0), Piece("b", 100.0), Piece("c", 100.0)]
    clips = plan_album(ALBUM, "Years", photos, pieces=pieces)
    assert [c.piece for c in clips] == ["a", "b", "c"]


def test_an_album_of_one_season_is_one_slideshow_of_all_its_years() -> None:
    photos = day(1, 8) + [photo(100 + i, 365 * 24 * 60 + i * 20) for i in range(8)]
    (clip,) = plan_album(ALBUM, "Two years", photos, whole=True)
    assert (clip.year, clip.part) == (WHOLE_ALBUM, 0)
    assert len(clip.photos) == 16
    assert (clip.title, clip.when) == ("Two years", "2024\N{EN DASH}2025")


def test_one_slideshow_per_year_and_part_zero_when_there_is_one() -> None:
    photos = day(1, 8) + [photo(100 + i, 365 * 24 * 60 + i * 20) for i in range(8)]
    clips = plan_album(ALBUM, "Two years", photos)
    assert [(c.year, c.part) for c in clips] == [(2024, 0), (2025, 0)]


def test_the_plan_is_the_same_every_time_and_follows_the_photos() -> None:
    photos = day(1, 10)
    (a,) = plan_album(ALBUM, "Trip", photos)
    (b,) = plan_album(ALBUM, "Trip", list(reversed(photos)))
    assert a.version == b.version
    (c,) = plan_album(ALBUM, "Trip", [*photos, photo(99, 300)])
    assert c.version != a.version
    (d,) = plan_album(ALBUM, "Trip", photos, seed=1)
    assert d.version != a.version, "another seed: another plan"


# --- the timeline -----------------------------------------------------------------------------


def test_the_timeline_has_no_gaps_and_starts_and_ends_well() -> None:
    photos = day(1, 4) + day(10, 4, start_minutes=600)  # two scenes
    (clip,) = plan_album(ALBUM, "Trip", photos)
    kinds = [s.kind for s in clip.shots]
    assert kinds[0] == "title" and kinds[-1] == "credits"
    for before, after in zip(clip.shots, clip.shots[1:], strict=False):
        end = before.start + before.seconds
        assert after.start == pytest.approx(end - after.transition_seconds)
    photo_shots = [s for s in clip.shots if s.kind == "photo"]
    first_of_scene = [s for s in photo_shots if s.transition is Transition.FADE_BLACK]
    assert [s.asset_id for s in first_of_scene] == [asset_id(1), asset_id(10)]
    assert all(s.transition is Transition.DISSOLVE for s in photo_shots if s not in first_of_scene)
    for s in photo_shots:
        assert 3.0 <= s.seconds - s.transition_seconds <= 5.0


def test_alike_photos_dissolve_longer() -> None:
    base = vector(7)
    near = base + 0.25 * vector(8)
    near /= np.linalg.norm(near)
    alike = [photo(1, 0, embedding=base), photo(2, 20, embedding=near)]
    unlike = [photo(1, 0, embedding=vector(3)), photo(2, 20, embedding=-vector(3))]
    rest = day(10, 5, start_minutes=600)
    (a,) = plan_album(ALBUM, "T", alike + rest)
    (b,) = plan_album(ALBUM, "T", unlike + rest)
    assert a.shots[2].transition_seconds > b.shots[2].transition_seconds


def painted(p: PlanPhoto, level: int) -> PlanPhoto:
    """The photo as a picture all of one light."""
    frame = replace(p.look.frame, signature=(level,) * (12 * 12 * 3))
    return replace(p, look=replace(p.look, frame=frame))


def test_a_dissolve_is_short_between_shapes_and_between_lights() -> None:
    base = vector(7)
    lying, standing = photo(1, 0, embedding=base), photo(2, 1, embedding=base, size=(960, 1280))
    assert _dissolve(lying, replace(lying, asset_id=asset_id(3))) == DISSOLVE_MAX
    assert _dissolve(lying, standing) == DISSOLVE_MIN
    assert _dissolve(painted(lying, 20), painted(lying, 235)) == DISSOLVE_MIN
    assert apart(painted(lying, 20), painted(lying, 235)) > FAR_APART > apart(lying, lying)


def test_standing_and_lying_photos_of_a_scene_change_less_often() -> None:
    shapes = "SLSLSLLSLS"
    scene = [
        photo(n, n, size=(960, 1280) if shape == "S" else (1280, 960))
        for n, shape in enumerate(shapes, start=1)
    ]
    again = _regroup(scene)
    assert sorted(p.asset_id for p in again) == sorted(p.asset_id for p in scene)
    changes = sum(1 for a, b in itertools.pairwise(again) if (a.aspect < 1) != (b.aspect < 1))
    assert changes <= 4 < 8
    for place, p in enumerate(again):
        assert abs(place - scene.index(p)) <= REACH, "never far from its time"


def test_a_scene_of_one_shape_keeps_its_time() -> None:
    scene = day(1, 9, step=1)
    assert _regroup(scene) == scene


def test_a_picture_far_apart_is_not_followed_by_one_like_the_picture_before() -> None:
    dark, light = 20, 235
    levels = [dark, light, dark, light, dark, light]
    scene = [painted(photo(n, n), v) for n, v in enumerate(levels, start=1)]
    again = [p.look.frame.signature[0] for p in _regroup(scene)]
    flips = sum(1 for a, b, c in zip(again, again[1:], again[2:], strict=False) if a == c != b)
    assert flips < 4


def test_an_album_mostly_without_people_goes_at_a_calm_pace() -> None:
    face = (Face((0.4, 0.2, 0.1, 0.1), 0.9),)
    landscapes = [photo(n, n) for n in range(1, 9)] + [photo(9, 9, faces=face)]
    people = [photo(n, n, faces=face) for n in range(1, 5)] + [photo(5, 5)]
    assert pace_of(landscapes) == CALM_SECONDS > pace_of(people) == PHOTO_SECONDS
    many = day(1, 90, step=1)
    (quick,) = plan_album(ALBUM, "T", many)
    (calm,) = plan_album(ALBUM, "T", many, pace=CALM_SECONDS)
    assert len(calm.photos) < 0.75 * len(quick.photos)
    stays = [s.seconds - s.transition_seconds for s in calm.shots if s.kind == "photo"]
    assert sum(stays) / len(stays) > 5.0
    assert Clip.from_dict(calm.to_dict()).pace == CALM_SECONDS
    assert "pace" not in quick.to_dict(), "the cut list of most slideshows as it was"


def test_without_culling_every_photo_is_shown_on_music_that_holds_it() -> None:
    poor = [photo(n, 600 + n * 20, score=0.1) for n in range(1, 4)]
    photos = day(10, 47, step=20) + poor
    short, long = Piece("short", 100.0, 20), Piece("long", 300.0, 60)
    (culled,) = plan_album(ALBUM, "T", photos, pieces=[short, long])
    assert culled.piece == "short" and len(culled.photos) == 20
    (every,) = plan_album(ALBUM, "T", photos, pieces=[short, long], cull=False)
    assert every.piece == "long" and len(every.photos) == 50, "the poor ones too"
    shorter = [Piece("a", 100.0, 20), Piece("b", 120.0, 24)]
    clips = plan_album(ALBUM, "T", photos, pieces=shorter, cull=False)
    assert sum(len(c.photos) for c in clips) == 50 and len(clips) == 3


def test_by_meaning_alike_photos_come_together_and_close_shots_are_broken_up() -> None:
    a, b = siglip(21), siglip(22)
    face = (Face((0.3, 0.2, 0.4, 0.5), 0.9),)
    photos = [
        replace(
            photo(n, n * 24 * 60, faces=face if n % 2 else ()),
            vector=alike(a if n % 2 else b, 0.9, 100 + n),
        )
        for n in range(1, 15)
    ]
    (clip,) = plan_album(ALBUM, "T", photos, order=MEANING)
    shots = [s for s in clip.shots if s.kind == "photo"]
    assert sorted(str(s.asset_id) for s in shots) == sorted(str(p.asset_id) for p in photos)
    assert [s.transition for s in shots[1:]] == [Transition.DISSOLVE] * (len(shots) - 1)
    close = "".join("C" if int(str(s.asset_id)[-4:], 16) % 2 else "." for s in shots)
    assert "CCCC" not in close, close
    assert close.count("C.") + close.count(".C") <= 6, "alike together, broken up only by runs"
    (in_time,) = plan_album(ALBUM, "T", photos)
    assert [s.asset_id for s in in_time.shots if s.kind == "photo"] == [p.asset_id for p in photos]


def test_without_credits_the_slideshow_ends_on_a_photo() -> None:
    (clip,) = plan_album(ALBUM, "Trip", day(1, 8), credits=False)
    assert clip.shots[-1].kind == "photo"


# --- the camera -------------------------------------------------------------------------------


def inside(inner: tuple[float, ...], outer: tuple[float, ...]) -> bool:
    ix, iy, iw, ih = inner
    ox, oy, ow, oh = outer
    eps = 1e-6
    return (
        ox - eps <= ix and oy - eps <= iy and ix + iw <= ox + ow + eps and iy + ih <= oy + oh + eps
    )


WHOLE = (0.0, 0.0, 1.0, 1.0)


def test_the_camera_keeps_the_faces_in_view_and_zooms_in_and_out_in_turn() -> None:
    region = (0.70, 0.20, 0.22, 0.40)  # faces near the right edge
    p = photo(1, 0, size=(1600, 1200), point=(0.8, 0.4), region=region)
    layout, (start, end) = camera(p, 0)
    assert layout is Layout.FILL
    for rect in (start, end):
        assert inside(rect, WHOLE)
        assert inside(region, rect), rect
        assert rect[2] * 1600 / (rect[3] * 1200) == pytest.approx(ASPECT)
    assert end[2] < start[2], "the first photo zooms in"
    _, (start2, end2) = camera(p, 1)
    assert end2[2] > start2[2], "the next zooms out"


def test_faces_too_large_for_a_close_frame_lower_the_zoom() -> None:
    region = (0.05, 0.05, 0.9, 0.62)
    p = photo(1, 0, size=(1920, 1080), point=(0.5, 0.4), region=region)
    _, (wide, close) = camera(p, 0)
    assert inside(region, close) and inside(region, wide)


def test_with_no_room_to_come_closer_the_camera_glides_and_keeps_the_faces() -> None:
    region = (0.30, 0.02, 0.40, 0.97)  # a tall face: no closer frame holds it
    p = photo(1, 0, size=(2000, 1000), point=(0.5, 0.5), region=region)
    _, (start, end) = camera(p, 0)
    assert start != end, "the camera moves"
    assert start[2:] == end[2:], "the same size: it glides"
    for rect in (start, end):
        assert inside(region, rect) and inside(rect, WHOLE)


def test_a_standing_photo_is_shown_whole_and_a_panorama_travelled() -> None:
    standing = photo(1, 0, size=(960, 1280))
    layout, (start, end) = camera(standing, 0)
    assert layout is Layout.BLURRED
    assert start == WHOLE and inside(end, WHOLE)
    panorama = photo(2, 0, size=(6000, 1500))
    layout, (start, end) = camera(panorama, 0)
    assert layout is Layout.PAN
    assert start[3] == end[3] == 1.0


@pytest.mark.parametrize("seed", [0, 1, 2, 3])
@pytest.mark.parametrize("point", [(0.05, 0.5), (0.5, 0.5), (0.97, 0.4)])
def test_a_panorama_is_travelled_along_a_part_around_the_eye_left_to_right(
    point: tuple[float, float], seed: int
) -> None:
    panorama = photo(2, 0, size=(6000, 1500), point=point)
    _, (start, end) = camera(panorama, seed, seed)
    width = start[2]
    assert start[2:] == end[2:] and inside(start, WHOLE) and inside(end, WHOLE)
    assert end[0] - start[0] == pytest.approx(PAN_TRAVEL * width), "a part, left to right"
    seen = [rect[0] <= point[0] <= rect[0] + width for rect in (start, end)]
    assert any(seen), "what draws the eye is in view"
    if 0.3 < point[0] < 0.7:
        assert all(seen)


def test_a_panorama_keeps_its_faces_in_view() -> None:
    region = (0.62, 0.3, 0.1, 0.4)
    panorama = photo(2, 0, size=(6000, 1500), point=(0.67, 0.5), region=region)
    _, (start, end) = camera(panorama, 0)
    assert start != end
    assert inside(region, start) and inside(region, end)


def test_the_cut_list_is_plain_data() -> None:
    (clip,) = plan_album(ALBUM, "Trip", day(1, 8))
    data = clip.to_dict()
    assert data["v"] >= 1 and data["album_id"] == str(ALBUM)
    assert isinstance(data["shots"][1]["move"], list)
    assert UUID(data["shots"][1]["asset_id"]) == asset_id(1)


def test_a_cut_list_comes_back_from_its_data() -> None:
    from showrunner.slideshow.plan import Clip

    (clip,) = plan_album(ALBUM, "Trip", day(1, 8))
    again = Clip.from_dict(clip.to_dict())
    assert again.to_dict() == clip.to_dict()
    assert again.version == clip.version
    assert (clip.title, clip.when) == ("Trip", "2024")


def test_the_report_says_why_each_photo_was_left_out_day_by_day() -> None:
    words = prompts()
    screenshot = words.vectors[words.texts.index("a screenshot of a phone screen")]
    same = vector(200)
    photos = [
        photo(1, 0, embedding=same, score=0.9),
        photo(2, 0.1, embedding=same, score=0.5),  # a near copy of 1
        photo(3, 1, embedding=screenshot),  # junk
        *[photo(10 + i, 2 + i * 5, score=0.3 + i / 100) for i in range(14)],  # all shown
        *[photo(40 + i, 24 * 60 + i * 20) for i in range(6)],  # the next day
    ]
    (clip,) = plan_album(ALBUM, "Trip", photos)
    report = clip.report
    assert report["reasons"] == {"series": 1, "junk": 1}
    assert sum(report["reasons"].values()) == clip.left_out
    first, second = report["days"]
    assert first["date"] == "2024-07-01" and first["photos"] == 17
    assert first["shown"] + first["series"] + first["junk"] == 17
    assert second == {"date": "2024-07-02", "photos": 6, "shown": 6}
    assert "report" not in clip.to_dict(), "not part of the cut list: nothing is drawn again"

    trace = {item["id"]: item for item in clip.trace}
    assert len(trace) == len(photos), "every photo of its time"
    assert trace[str(asset_id(1))]["fate"] == "shown"
    assert trace[str(asset_id(2))]["fate"] == "series"
    assert trace[str(asset_id(2))]["group"] == trace[str(asset_id(1))]["group"] == str(asset_id(1))
    assert trace[str(asset_id(3))]["fate"] == "junk" and trace[str(asset_id(3))]["group"] is None
    assert trace[str(asset_id(40))]["scene"] > trace[str(asset_id(1))]["scene"], "another day"
    assert "trace" not in clip.to_dict()


def test_a_walk_of_photos_each_like_the_one_before_is_not_one_series() -> None:
    from showrunner.slideshow.plan import series

    # Each photo drifts a little from the one before: alike to its neighbour, not to the first.
    rng = np.random.default_rng(5)
    v = vector(300)
    walk = []
    for i in range(12):
        walk.append(photo(500 + i, i * 1.0, embedding=v.copy()))
        step = rng.standard_normal(512).astype(np.float32)
        v = v + 0.3 * step / float(np.linalg.norm(step))
        v = v / float(np.linalg.norm(v))
    runs = series(walk)
    assert len(runs) > 3, [len(r) for r in runs]
    # A burst within seconds is still one series.
    same = vector(301)
    burst = [photo(600 + i, i * 0.05, embedding=same) for i in range(5)]
    assert [len(r) for r in series(burst)] == [5]
    # Two minutes apart is no burst.
    apart = [photo(700, 0, embedding=same), photo(701, 3, embedding=same)]
    assert [len(r) for r in series(apart)] == [1, 1]
