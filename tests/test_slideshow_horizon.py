# SPDX-License-Identifier: AGPL-3.0-or-later
"""Levelling the horizon (D-134): the fitting of GeoCalib finds the roll of fields made for a
known camera, the straight lines tell a turned picture and are level once it is turned back, the
rule turns only what both ways (or a sure GeoCalib) agree on, and never a photo that would lose a
face; the plan moves the camera over the levelled picture."""

import json
import math
from dataclasses import replace

import cv2
import numpy as np
import pytest
from test_slideshow_plan import ALBUM, day, photo

from fake_immich import asset_id
from showrunner.artwork.faces import Face
from showrunner.slideshow.horizon import (
    UNSURE,
    Horizon,
    angle,
    fit,
    kept,
    level_box,
    level_image,
    level_point,
    lines,
    measure,
    scale,
)
from showrunner.slideshow.plan import Clip, Shot, Transition, camera, level_of, plan_album


def camera_fields(
    roll: float, pitch: float, focal: float, size: tuple[int, int] = (480, 320)
) -> tuple[np.ndarray, np.ndarray]:
    """The up and latitude fields of a pinhole camera (degrees), as GeoCalib's network gives
    them: up (2, H, W), latitude (1, H, W) in radians."""
    w, h = size
    xs, ys = np.meshgrid(np.arange(w, dtype=np.float64), np.arange(h, dtype=np.float64))
    u, v = (xs - w / 2) / focal, (ys - h / 2) / focal
    r, p = math.radians(roll), math.radians(pitch)
    a, b, c = -math.sin(r) * math.cos(p), -math.cos(r) * math.cos(p), math.sin(p)
    up = np.stack([a - c * u, b - c * v])
    up /= np.linalg.norm(up, axis=0, keepdims=True)
    latitude = np.arcsin((u * a + v * b + c) / np.sqrt(u * u + v * v + 1))
    return up.astype(np.float32), latitude[None].astype(np.float32)


@pytest.mark.parametrize("roll", [-6.0, -1.2, 0.0, 2.5, 9.0])
def test_the_fitting_finds_the_roll_of_a_camera(roll: float) -> None:
    up, latitude = camera_fields(roll, pitch=-8.0, focal=380.0)
    sure = np.full(up.shape[1:], 0.9, np.float32)
    rng = np.random.default_rng(1)
    noisy = up + rng.normal(0, 0.01, up.shape).astype(np.float32)
    found, uncertainty = fit(noisy, sure, latitude, sure)
    assert found == pytest.approx(roll, abs=0.05)
    assert 0 < uncertainty < 0.5, "sure of a clean field"


def test_unsure_fields_give_a_large_uncertainty() -> None:
    up, latitude = camera_fields(3.0, pitch=0.0, focal=380.0)
    sure = np.full(up.shape[1:], 0.9, np.float32)
    _, sure_one = fit(up, sure, latitude, sure)
    _, unsure_one = fit(up, sure * 0.01, latitude, sure * 0.01)
    assert unsure_one > sure_one * 5


def test_a_field_with_no_answer_is_unsure_not_infinite() -> None:
    """Weights of zero (an even picture) leave nothing to fit: the uncertainty is UNSURE, which
    JSON and PostgreSQL take, where infinity stopped every sync."""
    up, latitude = camera_fields(3.0, pitch=0.0, focal=380.0)
    nothing = np.zeros(up.shape[1:], np.float32)
    roll, uncertainty = fit(up, nothing, latitude, nothing)
    assert uncertainty == UNSURE and math.isfinite(roll)
    horizon = Horizon(roll=roll, roll_uncertainty=uncertainty, lines=0.0, lines_sure=0.0)
    json.dumps(horizon.to_dict(), allow_nan=False)
    assert angle(horizon) == 0.0


def test_a_roll_that_is_not_a_number_counts_as_no_answer() -> None:
    class Broken:
        def roll(self, rgb: np.ndarray) -> tuple[float, float]:
            return math.nan, math.inf

    horizon = measure(np.full((200, 300, 3), 128, np.uint8), Broken())  # type: ignore[arg-type]
    assert horizon.roll is None and horizon.roll_uncertainty is None
    json.dumps(horizon.to_dict(), allow_nan=False)


def grid_picture(tilt: float) -> np.ndarray:
    """Level and upright lines (a building, a horizon), the content turned counter-clockwise by
    `tilt` degrees."""
    picture = np.full((800, 1200, 3), 200, np.uint8)
    for y in range(150, 700, 110):
        cv2.line(picture, (100, y), (1100, y), (30, 30, 30), 4)
    for x in range(250, 1000, 150):
        cv2.line(picture, (x, 100), (x, 700), (30, 30, 30), 4)
    matrix = cv2.getRotationMatrix2D((600, 400), tilt, 1.0)  # positive: counter-clockwise
    return cv2.warpAffine(picture, matrix, (1200, 800), borderMode=cv2.BORDER_REPLICATE)


@pytest.mark.parametrize("tilt", [-4.0, 2.5, 6.0])
def test_the_lines_tell_a_turned_picture_and_are_level_once_it_is_turned_back(tilt: float) -> None:
    found, sure = lines(grid_picture(tilt))
    assert found == pytest.approx(tilt, abs=0.3)
    assert sure > 0.5
    levelled, _ = lines(level_image(grid_picture(tilt), found))
    assert levelled == pytest.approx(0.0, abs=0.3)


def test_a_picture_without_lines_says_nothing() -> None:
    assert lines(np.full((600, 900, 3), 128, np.uint8)) == (0.0, 0.0)


def measured(
    roll: float | None, uncertainty: float = 1.0, tilt: float = 0.0, sure: float = 0.0
) -> Horizon:
    return Horizon(roll=roll, roll_uncertainty=uncertainty, lines=tilt, lines_sure=sure)


@pytest.mark.parametrize(
    ("horizon", "expected"),
    [
        (measured(2.0, 2.5, tilt=2.6, sure=0.5), 2.3),  # both agree: their mean, unsure or not
        (measured(2.0, 1.2), 2.0),  # GeoCalib sure, no lines
        (measured(2.0, 1.2, tilt=0.1, sure=0.1), 2.0),  # lines too unsure to count
        (measured(2.0, 2.0), 0.0),  # GeoCalib unsure alone
        (measured(2.0, 1.0, tilt=-1.5, sure=0.5), 0.0),  # the lines say the opposite
        (measured(0.5, 0.5), 0.0),  # level enough
        (measured(12.0, 0.5), 0.0),  # too far: more likely meant
        (measured(None, tilt=3.0, sure=0.9), 0.0),  # the lines alone never turn a photo
    ],
)
def test_the_rule_turns_only_what_it_is_sure_of(horizon: Horizon, expected: float) -> None:
    assert angle(horizon) == pytest.approx(expected)


def test_a_measure_keeps_its_version() -> None:
    horizon = measured(1.5, 0.9, tilt=1.2, sure=0.4)
    assert Horizon.from_dict(horizon.to_dict()) == horizon
    assert Horizon.from_dict({**horizon.to_dict(), "v": 0}) is None
    assert Horizon.from_dict(None) is None


def test_a_turned_picture_fills_its_frame() -> None:
    assert scale(0.0, 1.5) == pytest.approx(1.0)
    assert scale(3.0, 1.5) == pytest.approx(
        math.cos(math.radians(3)) + 1.5 * math.sin(math.radians(3))
    )
    assert scale(-3.0, 1 / 1.5) == pytest.approx(scale(3.0, 1.5)), "the same for a standing one"
    picture = np.full((300, 450, 3), 255, np.uint8)
    turned = level_image(picture, 7.0)
    assert turned.shape == picture.shape
    assert turned.min() == 255, "no empty corner"


def test_a_point_moves_with_the_picture() -> None:
    picture = np.zeros((600, 900), np.uint8)
    point = (0.7, 0.3)
    cv2.circle(picture, (round(point[0] * 900), round(point[1] * 600)), 6, 255, -1)
    turned = level_image(picture, 5.0)
    ys, xs = np.nonzero(turned > 128)
    expected = level_point(point, 5.0, 1.5)
    assert xs.mean() / 900 == pytest.approx(expected[0], abs=0.004)
    assert ys.mean() / 600 == pytest.approx(expected[1], abs=0.004)
    assert level_point((0.5, 0.5), 5.0, 1.5) == pytest.approx((0.5, 0.5))
    x, y, w, h = level_box((0.4, 0.4, 0.2, 0.2), 5.0, 1.5)
    assert x < 0.4 and y < 0.4 and w > 0.2 and h > 0.2, "larger: enlarged and turned"


def test_a_turn_that_would_cut_a_face_or_the_point_is_not_made() -> None:
    middle = [(0.45, 0.4, 0.1, 0.15)]
    edge = [(0.88, 0.05, 0.1, 0.15)]
    assert kept(3.0, 1.5, middle, (0.5, 0.47))
    assert not kept(3.0, 1.5, edge, (0.93, 0.12)), "the face would leave the picture"
    assert kept(3.0, 1.5, [*middle, (0.95, 0.9, 0.02, 0.03)], (0.5, 0.47)), (
        "a far one does not count"
    )
    assert kept(3.0, 1.5, [], (0.5, 0.5))
    assert not kept(3.0, 1.5, [], (0.95, 0.5)), "without faces: the point stays inside"
    assert not kept(10.0, 1.78, middle, (0.5, 0.47)), "enlarged too much"


def test_the_plan_turns_a_tilted_photo_and_moves_over_the_levelled_picture() -> None:
    tilted = replace(photo(1, 0), horizon=measured(3.0, 0.9, tilt=3.2, sure=0.5))
    assert level_of(tilted) == pytest.approx(3.1)
    assert level_of(photo(2, 0)) == 0.0, "not measured"
    face = Face(box=(0.86, 0.1, 0.12, 0.16), score=0.9)
    at_edge = replace(
        photo(3, 0, faces=(face,), point=(0.92, 0.18), region=(0.8, 0.02, 0.2, 0.35)),
        horizon=measured(3.0, 0.9),
    )
    assert level_of(at_edge) == 0.0, "the face would be cut"
    # The camera looks where the point of interest is in the levelled picture.
    off_centre = replace(photo(4, 0, point=(0.52, 0.42)), horizon=measured(3.0, 0.9))
    moved = level_point((0.52, 0.42), 3.1, off_centre.aspect)
    assert camera(off_centre, 0, level=3.1) == camera(photo(4, 0, point=moved), 0)
    assert camera(off_centre, 0, level=3.1) != camera(off_centre, 0)


def test_a_shot_keeps_its_turn_and_a_plan_without_it_is_as_before() -> None:
    shot = Shot("photo", 1.0, 4.0, Transition.DISSOLVE, 1.0, asset_id=asset_id(1), level=2.4)
    assert Shot.from_dict(shot.to_dict()) == shot
    assert "level" not in replace(shot, level=0.0).to_dict()
    photos = [replace(p, horizon=measured(3.0, 0.9)) for p in day(1, 8)]
    off = plan_album(ALBUM, "Trip", photos)
    on = plan_album(ALBUM, "Trip", photos, level=True)
    turned = [s.level for c in on for s in c.shots if s.kind == "photo"]
    assert turned and all(t == pytest.approx(3.0) for t in turned)
    assert all(s.level == 0.0 for c in off for s in c.shots)
    assert isinstance(on[0], Clip) and on[0].version != off[0].version, "drawn again"
