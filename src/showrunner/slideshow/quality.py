# SPDX-License-Identifier: AGPL-3.0-or-later
"""How much a photo is worth showing, and a vector of what it shows, from SigLIP 2 (D-129).

The vector (768 numbers) is close for photos that show alike things; the score compares it with
vectors of words made beforehand (`quality_prompts.json`, from tools/siglip_prompts.py): words of
a moment worth keeping (a happy moment, friends having fun) against words of what nobody wants
to see again (an empty wall, a document). The words were chosen on the answers of a person to
which photos of a family archive are worth showing: what is left out there is what a photo
shows, more than how sharp or bright it is.

The score orders photos within an album; it has no meaning alone, and no threshold.

The model runs in OpenCV (its DNN module), on the CPU, in the worker process. The photo is
prepared as SigLIP prepares it: squeezed to 224 x 224 (bicubic), the colours brought to -1..1."""

from __future__ import annotations

import base64
import json
import threading
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from showrunner.slideshow.models import SIGLIP2

SIDE = 224
SIZE = 768
PROMPTS = Path(__file__).parent / "quality_prompts.json"


def prepare(image: Image.Image) -> np.ndarray:
    """The input of the model: 1x3x224x224, float32."""
    picture = image.convert("RGB").resize((SIDE, SIDE), Image.Resampling.BICUBIC)
    rgb = np.asarray(picture, dtype=np.float32) / 255
    return np.ascontiguousarray(((rgb - 0.5) / 0.5).transpose(2, 0, 1)[np.newaxis])


class Viewer:
    """One model for the worker; calls are serialized, as an OpenCV net is not thread-safe."""

    def __init__(self, model: Path) -> None:
        # OpenCV's own engine, named so that a build with ONNX Runtime never takes its place.
        self._net = cv2.dnn.readNetFromONNX(str(model), cv2.dnn.ENGINE_OPENCV)
        self._lock = threading.Lock()

    def vector(self, image: Image.Image) -> np.ndarray:
        """The vector of a photo, of length 1."""
        with self._lock:
            self._net.setInput(prepare(image), "pixel_values")
            out = self._net.forward(["pooler_output"])
        return _normalized(np.asarray(out[0], dtype=np.float32).reshape(-1))


def pack(vector: np.ndarray) -> bytes:
    """As kept in the database: float16, 1.5 KB."""
    if vector.shape != (SIZE,):
        raise ValueError(f"a vector has {SIZE} numbers, not {vector.shape}")
    return vector.astype("<f2").tobytes()


def unpack(data: bytes) -> np.ndarray:
    return np.frombuffer(data, dtype="<f2").astype(np.float32)


@dataclass(frozen=True)
class Prompts:
    good: np.ndarray
    bad: np.ndarray
    """One row per word, each of length 1."""


@cache
def prompts() -> Prompts:
    data = json.loads(PROMPTS.read_text(encoding="utf-8"))
    if data["model"] != SIGLIP2.id:
        raise RuntimeError(f"quality_prompts.json is made for {data['model']}, not {SIGLIP2.id}")
    rows: dict[str, list[np.ndarray]] = {"good": [], "bad": []}
    for p in data["prompts"]:
        rows[p["group"]].append(
            np.frombuffer(base64.b64decode(p["vector"]), dtype="<f2").astype(np.float32)
        )
    return Prompts(good=np.stack(rows["good"]), bad=np.stack(rows["bad"]))


def score(vector: np.ndarray) -> float:
    """How much a photo is worth showing, against the other photos of its album: the mean
    likeness to the good words less the mean likeness to the bad ones."""
    words = prompts()
    v = _normalized(vector.astype(np.float32))
    return float((words.good @ v).mean() - (words.bad @ v).mean())


def _normalized(vector: np.ndarray) -> np.ndarray:
    norm = float(np.linalg.norm(vector))
    return vector / norm if norm > 0 else vector


__all__ = ["SIDE", "SIZE", "Viewer", "pack", "prepare", "prompts", "score", "unpack"]
