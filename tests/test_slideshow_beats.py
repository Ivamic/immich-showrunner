# SPDX-License-Identifier: AGPL-3.0-or-later
"""Beat This! around its model: the windows a piece is cut into and put together from, the
spectrogram, the logits handed to the network. The model itself is replaced by a stand-in that
answers with what it is shown; the real one is tried when SHOWRUNNER_TEST_BEAT_MODEL names its
folder."""

import os
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from showrunner.slideshow.beats import BORDER, CHUNK, MELS, BeatTracker, decode, window_starts
from showrunner.slideshow.music import FFT, FPS, RATE


class Mirror:
    """A stand-in for the model: the beat logit of a frame is the first mel of its window, the
    downbeat logit the second, so what comes out says which window it came from."""

    def __init__(self) -> None:
        self.windows: list[np.ndarray] = []

    def setInput(self, blob: np.ndarray, name: str) -> None:
        assert blob.shape == (1, CHUNK, MELS) and name == "spect"
        self.windows.append(blob)

    def forward(self, names: list[str]) -> tuple[np.ndarray, np.ndarray]:
        assert names == ["beat", "downbeat"]
        window = self.windows[-1]
        return window[:, :, 0].copy(), window[:, :, 1].copy()


def tracker(net: Any, bank: np.ndarray | None = None) -> BeatTracker:
    found = BeatTracker.__new__(BeatTracker)
    found._net = net
    found._bank = bank if bank is not None else np.eye(FFT // 2 + 1, MELS, dtype=np.float32)
    return found


@pytest.mark.parametrize("frames", [1501, CHUNK - 2 * BORDER + 1, 3000, 6320, 13831])
def test_the_windows_cover_every_frame_inside_their_borders(frames: int) -> None:
    starts = window_starts(frames)
    assert starts[0] == -BORDER
    assert starts[-1] + CHUNK - BORDER == frames, "the last window ends with the piece"
    covered = np.zeros(frames, bool)
    for start in starts:
        covered[max(0, start + BORDER) : min(frames, start + CHUNK - BORDER)] = True
    assert covered.all()


def test_a_short_piece_is_one_window_padded() -> None:
    assert window_starts(800) == [-BORDER]
    spectrogram = np.zeros((800, MELS), np.float32)
    spectrogram[:, 0] = np.arange(800)
    net = Mirror()
    beat, _ = tracker(net).logits(spectrogram)
    np.testing.assert_array_equal(beat, np.arange(800))
    assert net.windows[0][0, BORDER + 800 :].sum() == 0, "zeros after the piece"


def test_the_windows_are_put_together_keeping_the_earlier() -> None:
    frames = 4000
    spectrogram = np.zeros((frames, MELS), np.float32)
    spectrogram[:, 0] = np.arange(frames)
    spectrogram[:, 1] = -np.arange(frames)
    net = Mirror()
    beat, downbeat = tracker(net).logits(spectrogram)
    np.testing.assert_array_equal(beat, np.arange(frames))
    np.testing.assert_array_equal(downbeat, -np.arange(frames))
    assert len(net.windows) == len(window_starts(frames))


def test_the_last_window_overlaps_and_the_earlier_wins() -> None:
    frames = 2000  # windows at -6 and 506: they overlap far more than their borders
    spectrogram = np.zeros((frames, MELS), np.float32)
    calls: list[int] = []

    class Numbered(Mirror):
        def forward(self, names: list[str]) -> tuple[np.ndarray, np.ndarray]:
            calls.append(len(calls))
            value = np.full((1, CHUNK), 10.0 + len(calls), np.float32)
            return value, value

    beat, _ = tracker(Numbered()).logits(spectrogram)
    # The later window runs first (11), the earlier second (12) and keeps its frames.
    assert beat[0] == 12 and beat[CHUNK - 2 * BORDER - 1] == 12
    assert beat[CHUNK - 2 * BORDER] == 11 and beat[-1] == 11


def test_the_logits_become_beats_and_bars() -> None:
    frames = 1000
    beat = np.full(frames, -8.0)
    downbeat = np.full(frames, -8.0)
    beat[20::25] = 6.0  # 120 a minute
    downbeat[20::100] = 6.0  # four in a bar
    found = decode(beat, downbeat)
    assert found.meter == 4
    np.testing.assert_allclose(found.beats * FPS, np.arange(20, frames, 25))
    np.testing.assert_allclose(found.downbeats * FPS, np.arange(20, frames, 100))
    assert found.pulse == 1.0, "the network is sure of every beat"
    beat[20::50] = -8.0  # now of every other one only
    halved = decode(beat, downbeat)
    assert halved.pulse == pytest.approx(0.5, abs=0.05)
    np.testing.assert_allclose(halved.sure * FPS, np.arange(45, frames, 50))


def test_the_spectrogram_is_the_authors() -> None:
    bank = np.zeros((FFT // 2 + 1, MELS), np.float32)
    bank[24, 0] = 1.0  # the bin of 516.8 Hz
    found = tracker(Mirror(), bank)
    t = np.arange(RATE * 2) / RATE
    mean = (0.5 * np.sin(2 * np.pi * (24 * RATE / FFT) * t)).astype(np.float32)
    spectrogram = found.spectrogram(mean)
    assert spectrogram.shape == (1 + len(mean) // 441, MELS)
    # A sine of amplitude a gives a peak of a * sum(window) / 2 = a * FFT / 4, divided by
    # sqrt(FFT): log(1 + 1000 * 0.5 * 1024 / 4 / 32).
    assert spectrogram[50, 0] == pytest.approx(np.log1p(1000 * 0.5 * 8), rel=1e-3)
    assert spectrogram[50, 1:].max() == 0


def test_a_filterbank_of_another_size_is_refused(tmp_path: Path) -> None:
    np.zeros(10, "<f4").tofile(tmp_path / "bank.bin")
    with pytest.raises(ValueError):
        BeatTracker(tmp_path / "missing.onnx", tmp_path / "bank.bin")


MODEL = os.environ.get("SHOWRUNNER_TEST_BEAT_MODEL", "")


@pytest.mark.skipif(not MODEL, reason="SHOWRUNNER_TEST_BEAT_MODEL is not set (the 190 MB model)")
def test_the_real_model_hears_a_steady_beat() -> None:
    # 40 s at 100 beats a minute: a kick on every beat, louder with a chord on the first of four.
    mean = np.zeros(RATE * 40, np.float32)
    t = np.arange(int(0.3 * RATE)) / RATE
    kick = np.sin(2 * np.pi * (55 + 90 * np.exp(-t * 30)) * t) * np.exp(-t * 10)
    chord = sum(np.sin(2 * np.pi * f * t) for f in (261.63, 329.63, 392.0)) * np.exp(-t * 3)
    for beat in range(int(40 / 0.6)):
        at = int(beat * 0.6 * RATE)
        sound = kick + 0.3 * chord if beat % 4 == 0 else 0.35 * kick
        mean[at : at + len(t)] += sound[: len(mean) - at].astype(np.float32)
    folder = Path(MODEL)
    found = BeatTracker(folder / "beat_this.onnx", folder / "mel-filterbank.bin").track(
        0.5 * mean / np.abs(mean).max()
    )
    intervals = np.diff(found.beats)
    assert 60 / np.median(intervals) == pytest.approx(100, abs=2)
    assert np.median(np.diff(found.downbeats)) == pytest.approx(4 * 0.6, abs=0.05)


def test_the_beats_the_network_is_sure_of_are_its_own_not_the_dbns() -> None:
    frames = 1000
    beat = np.full(frames, -8.0)
    downbeat = np.full(frames, -8.0)
    beat[20::25] = -1.0  # a steady beat it only guesses
    beat[333] = 4.0  # and one it is sure of, off that beat
    beat[332] = beat[334] = 1.0
    beat[336] = 2.0  # the same beat again, a dip between: once
    found = decode(beat, downbeat)
    assert 333 not in np.round(found.beats * FPS)
    np.testing.assert_allclose(found.sure * FPS, [333])
