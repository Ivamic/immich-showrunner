# SPDX-License-Identifier: AGPL-3.0-or-later
"""Levelling the horizon of a photo (D-134): how much it is turned, whether to turn it back,
and the picture turned and enlarged so that no corner is empty.

Two ways to tell how a photo is turned, each kept with the look of the photo:

- GeoCalib (Veicht, Sarlin, Lindenberger, Pollefeys, ECCV 2024; code Apache-2.0, weights CC BY
  4.0; https://github.com/cvg/GeoCalib) learns, for every point of the picture, where up is and
  how far above the horizon the point lies, and finds the camera that fits these fields best,
  with how sure it is of the roll. Its network runs in OpenCV DNN (`tools/export_geocalib.py`);
  the fitting, a Levenberg-Marquardt over roll, pitch and focal length, is GeoCalib's own
  (`geocalib/lm_optimizer.py`), written again here in numpy for the pinhole camera.
- The straight lines of the picture (OpenCV LSD): long lines meant to be level or upright.

A photo is turned back only when they agree, or GeoCalib is sure and the lines do not say the
opposite, and only by 0.7 to 10 degrees. It is not turned when a face that matters, or the point
the camera looks at, would leave the picture: enlarging after the turn cuts its edges.

Angles are in degrees; a positive one means the content is turned counter-clockwise, and the
photo is turned clockwise by it to level it."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

HORIZON_VERSION = 1
"""Raised when the way the horizon is measured changes, so kept measures are made again."""

NET_SIDE = 320
"""Short side of the picture the network of GeoCalib looks at; both sides multiples of 32."""
NET_MULTIPLE = 32
LINES_SIDE = 1024
"""Long side the straight lines are looked for at."""
NEAR_DEGREES = 12.0
"""A line counts as meant to be level or upright within this many degrees."""

AGREE = 1.2
"""Both ways agree within this many degrees: the photo is turned by their mean."""
LINES_SURE = 0.2
"""The lines are sure enough to count (share of the lines that agree, see `lines`)."""
GEOCALIB_SURE = 1.5
"""GeoCalib is sure enough on its own: the uncertainty of the roll, in degrees."""
UNSURE = 180.0
"""The uncertainty of a roll GeoCalib can say nothing about (an even picture), in degrees: no
roll is less sure than that, and unlike infinity it can be kept in JSON."""
MIN_ANGLE = 0.7
MAX_ANGLE = 10.0
MAX_SCALE = 1.25
"""A photo that would have to be enlarged more than this to fill its frame stays as it is."""
FACE_MARGIN = 0.01
POINT_MARGIN = 0.1
"""How far inside the levelled picture a face, or without faces the point of interest, has to
stay, as a share of the picture."""
KEPT_FACE = 0.15
"""Faces at least this share of the largest one matter (as for the focus)."""


@dataclass(frozen=True)
class Horizon:
    """How a photo is turned, as measured both ways."""

    roll: float | None
    """GeoCalib's roll; None when the model was not there."""
    roll_uncertainty: float | None
    lines: float
    """The tilt of the straight lines; 0 when there are too few."""
    lines_sure: float
    """0 to 1: how many of the long lines agree, weighted by their length."""

    def to_dict(self) -> dict[str, Any]:
        return {
            "v": HORIZON_VERSION,
            "roll": None if self.roll is None else round(self.roll, 3),
            "roll_uncertainty": (
                None if self.roll_uncertainty is None else round(self.roll_uncertainty, 3)
            ),
            "lines": round(self.lines, 3),
            "lines_sure": round(self.lines_sure, 3),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> Horizon | None:
        """None for a measure made by another version: it is to be made again."""
        if not data or data.get("v") != HORIZON_VERSION:
            return None
        return cls(
            roll=None if data.get("roll") is None else float(data["roll"]),
            roll_uncertainty=(
                None if data.get("roll_uncertainty") is None else float(data["roll_uncertainty"])
            ),
            lines=float(data["lines"]),
            lines_sure=float(data["lines_sure"]),
        )


def measure(rgb: np.ndarray, geocalib: GeoCalib | None) -> Horizon:
    """How the photo (RGB, upright) is turned. Blocking: run it in the worker."""
    tilt, sure = lines(rgb)
    roll, uncertainty = geocalib.roll(rgb) if geocalib is not None else (None, None)
    if roll is not None and not math.isfinite(roll):
        roll, uncertainty = None, None  # no answer: the photo stays as it is
    return Horizon(roll=roll, roll_uncertainty=uncertainty, lines=tilt, lines_sure=sure)


def angle(horizon: Horizon) -> float:
    """How far to turn the photo back (D-134), 0 to leave it as it is."""
    lines_count = horizon.lines_sure >= LINES_SURE
    roll, uncertainty = horizon.roll, horizon.roll_uncertainty
    if roll is None or uncertainty is None:
        return 0.0  # the lines alone turned too many photos the wrong way
    if lines_count and abs(roll - horizon.lines) <= AGREE:
        found = (roll + horizon.lines) / 2
    elif uncertainty <= GEOCALIB_SURE and not (lines_count and roll * horizon.lines < 0):
        found = roll
    else:
        return 0.0
    return found if MIN_ANGLE <= abs(found) <= MAX_ANGLE else 0.0


# --- turning the picture -----------------------------------------------------------------------


def scale(degrees: float, aspect: float) -> float:
    """How much a picture of this aspect (width / height) is enlarged after turning it, so that
    it fills the same frame."""
    theta = math.radians(abs(degrees))
    return math.cos(theta) + max(aspect, 1 / aspect) * math.sin(theta)


def level_point(point: tuple[float, float], degrees: float, aspect: float) -> tuple[float, float]:
    """Where a point (shares of width and height) of the photo lies in the levelled picture."""
    theta = math.radians(degrees)  # clockwise on the screen, y down
    s = scale(degrees, aspect)
    x, y = (point[0] - 0.5) * aspect, point[1] - 0.5  # in heights, from the middle
    tx = s * (x * math.cos(theta) - y * math.sin(theta))
    ty = s * (x * math.sin(theta) + y * math.cos(theta))
    return (tx / aspect + 0.5, ty + 0.5)


def level_box(
    box: Sequence[float], degrees: float, aspect: float
) -> tuple[float, float, float, float]:
    """The box (x, y, width, height as shares) around a box of the photo once levelled, not
    clipped to the picture."""
    x, y, w, h = box
    corners = [
        level_point(c, degrees, aspect) for c in ((x, y), (x + w, y), (x, y + h), (x + w, y + h))
    ]
    xs, ys = [c[0] for c in corners], [c[1] for c in corners]
    return (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))


def kept(
    degrees: float,
    aspect: float,
    faces: Sequence[Sequence[float]],
    point: tuple[float, float],
) -> bool:
    """Whether turning by `degrees` keeps what matters: every face (boxes as shares) that
    matters whole inside the levelled picture, or without faces the point of interest well
    inside it; and the photo not enlarged too much."""
    if scale(degrees, aspect) > MAX_SCALE:
        return False
    if faces:
        largest = max(f[2] * f[3] for f in faces)
        for face in faces:
            if face[2] * face[3] < largest * KEPT_FACE:
                continue
            x, y, w, h = level_box(face, degrees, aspect)
            if (
                x < FACE_MARGIN
                or y < FACE_MARGIN
                or x + w > 1 - FACE_MARGIN
                or y + h > 1 - FACE_MARGIN
            ):
                return False
        return True
    px, py = level_point(point, degrees, aspect)
    return POINT_MARGIN <= px <= 1 - POINT_MARGIN and POINT_MARGIN <= py <= 1 - POINT_MARGIN


def level_image(image: np.ndarray, degrees: float) -> np.ndarray:
    """The picture turned clockwise by `degrees` and enlarged to fill its own size."""
    h, w = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((w / 2, h / 2), -degrees, scale(degrees, w / h))
    return cv2.warpAffine(
        image, matrix, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
    )


# --- the straight lines ------------------------------------------------------------------------


def lines(rgb: np.ndarray) -> tuple[float, float]:
    """The tilt of the long straight lines meant to be level or upright, and how sure it is.
    Upright lines near the middle count most: lines near the edges lean by perspective."""
    h0, w0 = rgb.shape[:2]
    k = LINES_SIDE / max(h0, w0)
    small = cv2.resize(
        rgb, (max(1, round(w0 * k)), max(1, round(h0 * k))), interpolation=cv2.INTER_AREA
    )
    grey = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY)
    h, w = grey.shape
    diagonal = math.hypot(w, h)
    found = cv2.createLineSegmentDetector().detect(grey)[0]
    if found is None:
        return 0.0, 0.0
    deviations: list[float] = []
    weights: list[float] = []
    for x1, y1, x2, y2 in found.reshape(-1, 4):
        length = math.hypot(x2 - x1, y2 - y1)
        if length < 0.06 * diagonal:
            continue
        a = math.degrees(math.atan2(-(y2 - y1), x2 - x1))  # y up
        a = (a + 90) % 180 - 90
        if abs(a) <= NEAR_DEGREES:
            # Level lines lean by perspective more often: they count less.
            deviations.append(a)
            weights.append(length * 0.5)
        elif abs(abs(a) - 90) <= NEAR_DEGREES:
            middle = 1 - abs((x1 + x2) / 2 - w / 2) / (w / 2)
            deviations.append(a - 90 if a > 0 else a + 90)
            weights.append(length * (0.3 + 0.7 * middle))
    if len(deviations) < 3:
        return 0.0, 0.0
    d, wt = np.array(deviations), np.array(weights)
    order = np.argsort(d)
    cumulative = np.cumsum(wt[order])
    median = float(d[order][np.searchsorted(cumulative, cumulative[-1] / 2)])
    near = np.abs(d - median) <= 1.0
    tilt = float(np.average(d[near], weights=wt[near]))
    sure = float(wt[near].sum() / wt.sum()) * min(1.0, float(wt[near].sum()) / (0.5 * diagonal))
    return tilt, sure


# --- GeoCalib ----------------------------------------------------------------------------------


class GeoCalib:
    """The network of GeoCalib in OpenCV DNN, and its fitting in numpy."""

    def __init__(self, model: Path) -> None:
        self._net = cv2.dnn.readNetFromONNX(str(model))

    def roll(self, rgb: np.ndarray) -> tuple[float, float]:
        """The roll of the camera and its uncertainty, in degrees."""
        h, w = rgb.shape[:2]
        if w >= h:
            nh, nw = NET_SIDE, int(NET_SIDE * w / h)
        else:
            nh, nw = int(NET_SIDE * h / w), NET_SIDE
        picture = cv2.resize(rgb, (nw, nh), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
        ch, cw = nh // NET_MULTIPLE * NET_MULTIPLE, nw // NET_MULTIPLE * NET_MULTIPLE
        top, left = (nh - ch) // 2, (nw - cw) // 2
        picture = picture[top : top + ch, left : left + cw]
        self._net.setInput(np.ascontiguousarray(picture.transpose(2, 0, 1)[None]))
        up, up_sure, latitude, latitude_sure = self._net.forward(["up", "upc", "lat", "latc"])
        return fit(up[0], up_sure[0], latitude[0], latitude_sure[0], nw / w / (nh / h))


def fit(
    up: np.ndarray,
    up_sure: np.ndarray,
    latitude: np.ndarray,
    latitude_sure: np.ndarray,
    aspect_scale: float = 1.0,
    steps: int = 30,
) -> tuple[float, float]:
    """The roll (and its uncertainty, degrees) of the pinhole camera whose up and latitude
    fields fit the network's best: up (2, H, W), latitude (1, H, W) in radians, their
    confidences (H, W). As GeoCalib's optimizer: residuals of the up vectors and of the sine of
    the latitudes, Huber loss of scale 0.01 weighted by the confidences, Levenberg-Marquardt from
    a level camera with a focal length of 0.7 of the long side; the uncertainty from the inverse
    of the Hessian over roll, pitch and focal length."""
    h, w = up_sure.shape
    xs, ys = np.meshgrid(np.arange(w, dtype=np.float64), np.arange(h, dtype=np.float64))
    pixels = (xs.ravel() - w / 2, ys.ravel() - h / 2)
    target_up = up.reshape(2, -1).T.astype(np.float64)
    target_lat = np.sin(latitude.reshape(-1).astype(np.float64))
    up_weight = up_sure.reshape(-1).astype(np.float64)
    lat_weight = latitude_sure.reshape(-1).astype(np.float64)

    def fields(theta: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        roll, pitch, log_focal = theta
        focal = math.exp(log_focal)
        u, v = pixels[0] / (focal * aspect_scale), pixels[1] / focal
        sr, cr, sp, cp = math.sin(roll), math.cos(roll), math.sin(pitch), math.cos(pitch)
        a, b, c = -sr * cp, -cr * cp, sp  # gravity
        field = np.stack([a - c * u, b - c * v], 1)
        field /= np.linalg.norm(field, axis=1, keepdims=True)
        return field, (u * a + v * b + c) / np.sqrt(u * u + v * v + 1)

    def cost(theta: np.ndarray) -> tuple[float, np.ndarray, np.ndarray]:
        field, lat = fields(theta)
        residual = np.concatenate([(target_up - field).reshape(-1), target_lat - lat])
        squared_up = ((target_up - field) ** 2).sum(1) / 1e-4
        squared_lat = (target_lat - lat) ** 2 / 1e-4
        huber = [
            np.where(x <= 1, x, 2 * np.sqrt(x + 1e-8) - 1) * 1e-4 for x in (squared_up, squared_lat)
        ]
        total = float((huber[0] * up_weight).mean() + (huber[1] * lat_weight).mean())
        weight = np.concatenate(
            [
                np.repeat(
                    np.where(squared_up <= 1, 1.0, 1 / np.sqrt(squared_up + 1e-8)) * up_weight, 2
                ),
                np.where(squared_lat <= 1, 1.0, 1 / np.sqrt(squared_lat + 1e-8)) * lat_weight,
            ]
        )
        return total, residual, weight

    def jacobian(theta: np.ndarray, log_focal: bool = True) -> np.ndarray:
        base = np.concatenate([part.reshape(-1) for part in fields(theta)])
        columns = []
        for k in range(3):
            step = np.zeros(3)
            step[k] = 1e-6
            moved = np.concatenate([part.reshape(-1) for part in fields(theta + step)])
            column = (moved - base) / 1e-6
            if k == 2 and not log_focal:
                column /= math.exp(theta[2])
            columns.append(column)
        return np.stack(columns, 1)

    theta = np.array([0.0, 0.0, math.log(0.7 * max(h, w))])
    damping = 0.1
    previous, residual, weight = cost(theta)
    for _ in range(steps):
        jac = jacobian(theta)
        weighted = jac * weight[:, None]
        hessian = weighted.T @ jac
        gradient = weighted.T @ residual
        damped = hessian + np.diag(np.clip(np.diag(hessian) * damping, 1e-6, None))
        try:
            delta = np.linalg.solve(damped, gradient)
        except np.linalg.LinAlgError:
            break
        theta = theta + delta  # GeoCalib keeps the step whether or not the cost fell
        new, residual, weight = cost(theta)
        damping = float(np.clip(damping * (10 if new > previous else 0.1), 1e-6, 1e2))
        if math.isclose(new, previous, rel_tol=1e-8, abs_tol=1e-8):
            break
        previous = new
    jac = jacobian(theta, log_focal=False)
    hessian = (jac * weight[:, None]).T @ jac
    try:
        uncertainty = math.degrees(math.sqrt(max(0.0, float(np.linalg.inv(hessian)[0, 0]))))
    except np.linalg.LinAlgError:
        uncertainty = UNSURE
    if not math.isfinite(uncertainty):
        uncertainty = UNSURE
    return math.degrees(theta[0]), min(uncertainty, UNSURE)


__all__ = [
    "GeoCalib",
    "Horizon",
    "angle",
    "fit",
    "kept",
    "level_box",
    "level_image",
    "level_point",
    "lines",
    "measure",
    "scale",
]
