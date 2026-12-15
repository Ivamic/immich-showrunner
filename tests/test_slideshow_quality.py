# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a photo is worth showing, from its SigLIP 2 vector against the words made beforehand."""

import os
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from showrunner.slideshow import quality
from showrunner.slideshow.models import SIGLIP2
from showrunner.slideshow.quality import SIDE, SIZE, Viewer, pack, prepare, prompts, score, unpack


def test_the_siglip_model_is_pinned() -> None:
    assert "/resolve/dedd1e35000301332db9d8d769b3c0f9d5af72ad/" in SIGLIP2.url
    assert SIGLIP2.url.endswith("/onnx/vision_model.onnx"), "float32: the others fail in OpenCV"
    assert len(SIGLIP2.sha256) == 64
    assert SIGLIP2.license == "Apache-2.0"


def test_a_photo_is_squeezed_as_siglip_prepares_it() -> None:
    portrait = Image.new("RGB", (300, 600), (255, 0, 0))
    portrait.paste((0, 0, 255), (0, 0, 300, 100))  # at the top: kept, squeezed, not cut off
    x = prepare(portrait)
    assert x.shape == (1, 3, SIDE, SIDE)
    assert x.dtype == np.float32
    assert np.allclose(x[0, 2, :20, SIDE // 2], 1.0, atol=1e-3), "blue at the top, -1..1"
    assert np.allclose(x[0, 0, -20:, SIDE // 2], 1.0, atol=1e-3), "red below"
    assert np.allclose(x[0, 1], -1.0, atol=1e-3), "no green anywhere"


def test_a_vector_is_kept_in_one_and_a_half_kilobytes() -> None:
    vector = np.random.default_rng(1).standard_normal(SIZE).astype(np.float32)
    vector /= np.linalg.norm(vector)
    data = pack(vector)
    assert len(data) == 1536
    assert float(unpack(data) @ vector) > 0.9999
    with pytest.raises(ValueError):
        pack(vector[:10])


def test_the_words_are_made_for_the_model() -> None:
    words = prompts()
    assert words.good.shape[1] == words.bad.shape[1] == SIZE
    assert len(words.good) >= 3 and len(words.bad) >= 3
    assert np.allclose(np.linalg.norm(words.good, axis=1), 1, atol=1e-2)


def test_a_photo_like_the_good_words_scores_above_one_like_the_bad() -> None:
    words = prompts()
    moment = words.good.mean(0)
    wall = words.bad.mean(0)
    assert score(moment) > 0 > score(wall)
    assert score(moment) == pytest.approx(score(moment * 3), abs=1e-6), "the length is no matter"


def test_words_of_another_model_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = tmp_path / "quality_prompts.json"
    other.write_text('{"model": "another@123", "prompts": []}', encoding="utf-8")
    monkeypatch.setattr(quality, "PROMPTS", other)
    quality.prompts.cache_clear()
    try:
        with pytest.raises(RuntimeError):
            quality.prompts()
    finally:
        quality.prompts.cache_clear()


MODEL = os.environ.get("SHOWRUNNER_TEST_SIGLIP_MODEL", "")


@pytest.mark.skipif(not MODEL, reason="SHOWRUNNER_TEST_SIGLIP_MODEL is not set (the 372 MB model)")
def test_the_real_model_tells_alike_photos() -> None:
    rng = np.random.default_rng(3)
    base = (rng.random((48, 64, 3)) * 255).astype(np.uint8)
    photo = Image.fromarray(base).resize((640, 480), Image.Resampling.BICUBIC)
    copy = photo.resize((600, 450)).rotate(2)
    other = Image.fromarray(255 - base[::-1]).resize((640, 480), Image.Resampling.NEAREST)
    viewer = Viewer(Path(MODEL))
    a, b, c = (viewer.vector(p) for p in (photo, copy, other))
    assert a.shape == (SIZE,)
    assert abs(float(np.linalg.norm(a)) - 1) < 1e-4
    assert float(a @ b) > float(a @ c)
