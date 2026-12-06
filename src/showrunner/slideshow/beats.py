# SPDX-License-Identifier: AGPL-3.0-or-later
"""The beats and the first beats of the bars of a piece, found by Beat This! (Foscarin, Schlüter
and Widmer, ISMIR 2024; MIT), run in OpenCV on the CPU.

The model sees a log-mel spectrogram, 50 frames a second, and gives for each frame how likely a
beat and a first beat of a bar are there. Everything around the model is done here as the
authors' own inference does it, so that the beats are theirs:

- the sound is the mean of the channels at 22050 Hz (not FFmpeg's mono, which is louder and so
  moves beats, as the features are logarithmic);
- the spectrogram is the magnitude of a short-time Fourier transform (1024 samples, a periodic
  Hann window, centred with reflected edges, divided by the square root of 1024), projected on the
  authors' mel filterbank (downloaded with the model), then log(1 + 1000 x);
- the model takes windows of 1500 frames (30 s); a longer piece is cut into windows that overlap
  by 6 frames on either side, an earlier window's frames are kept over a later one's, and the last
  window ends at the end of the piece;
- the beats and the first beats of the bars are decoded from the probabilities by a dynamic
  Bayesian network (`dbn.py`), as the authors offer instead of picking peaks: it keeps the beat
  through passages where the model is unsure, and a bar always has 3 or 4 beats.

Blocking: run it in the worker."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from showrunner.slideshow import dbn
from showrunner.slideshow.music import FFT, FPS, magnitudes

CHUNK = 1500
BORDER = 6
MELS = 128
EPSILON = 1e-5
"""Probabilities are kept this far from 0 and 1, which the network can not take."""


@dataclass(frozen=True)
class Beats:
    beats: np.ndarray
    """Seconds."""
    downbeats: np.ndarray
    """Seconds, each one of the beats."""
    meter: int
    """Beats in a bar: 3 or 4."""
    pulse: float
    """The share of the beats the network itself is sure of (more likely than not, within 2
    frames): low for music without a beat, whose beats the network only guesses."""
    sure: np.ndarray
    """Seconds: where the network itself is sure of a beat (the likeliest frame of each stretch
    more likely than not), whether the DBN keeps a beat there or not: what music without a
    steady beat is followed by, as the DBN holds a tempo such music does not keep."""


class BeatTracker:
    """The model, loaded once for the worker."""

    def __init__(self, model: Path, filterbank: Path) -> None:
        bank = np.fromfile(filterbank, dtype="<f4")
        if bank.size != (FFT // 2 + 1) * MELS:
            raise ValueError(f"{filterbank} is not a filterbank of {MELS} mels")
        self._bank = bank.reshape(FFT // 2 + 1, MELS)
        # OpenCV's own engine, named so that a build with ONNX Runtime never takes its place.
        self._net = cv2.dnn.readNetFromONNX(str(model), cv2.dnn.ENGINE_OPENCV)

    def track(self, mean: np.ndarray) -> Beats:
        """The beats of a piece; `mean` is the mean of its channels at 22050 Hz."""
        return decode(*self.logits(self.spectrogram(mean)))

    def spectrogram(self, mean: np.ndarray) -> np.ndarray:
        """Frames by mels."""
        spectrum = magnitudes(mean) / np.sqrt(FFT)
        result: np.ndarray = np.log1p(1000 * (spectrum @ self._bank)).astype(np.float32)
        return result

    def logits(self, spectrogram: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """How likely a beat and a first beat of a bar are in each frame, as logits."""
        n = len(spectrogram)
        beat = np.full(n, -1000.0, np.float32)
        downbeat = np.full(n, -1000.0, np.float32)
        for start in reversed(window_starts(n)):  # earlier windows written last, so kept
            window = np.zeros((1, CHUNK, MELS), np.float32)
            first, last = max(start, 0), min(start + CHUNK, n)
            window[0, first - start : last - start] = spectrogram[first:last]
            self._net.setInput(window, "spect")
            found_beat, found_downbeat = self._net.forward(["beat", "downbeat"])
            keep_from, keep_to = start + BORDER, min(start + CHUNK - BORDER, n)
            count = keep_to - keep_from
            beat[keep_from:keep_to] = np.asarray(found_beat).reshape(-1)[BORDER : BORDER + count]
            downbeat[keep_from:keep_to] = np.asarray(found_downbeat).reshape(-1)[
                BORDER : BORDER + count
            ]
        return beat, downbeat


def window_starts(frames: int) -> list[int]:
    """Where the windows of a piece of `frames` frames start (the first before the piece, so that
    its border falls outside it)."""
    starts = list(range(-BORDER, frames - BORDER, CHUNK - 2 * BORDER))
    if frames > CHUNK - 2 * BORDER:
        starts[-1] = frames - (CHUNK - BORDER)
    return starts


def decode(
    beat: np.ndarray, downbeat: np.ndarray, transition_lambda: float = dbn.TRANSITION_LAMBDA
) -> Beats:
    """The beats from the logits of the model, as Beat This! hands them to the network:
    probabilities of a beat that is not the first of its bar, and of a first beat."""
    beat_p = _likely(beat)
    downbeat_p = _likely(downbeat)
    likely = np.stack([np.maximum(beat_p - downbeat_p, EPSILON / 2), downbeat_p], axis=1)
    found = dbn.decode(likely, FPS, transition_lambda=transition_lambda)
    beats = found.beats / FPS
    kept = [beat_p[max(0, f - 2) : f + 3].max() > 0.5 for f in found.beats]
    pulse = float(np.mean(kept)) if kept else 0.0
    return Beats(beats, beats[found.numbers == 1], found.meter, pulse, _sure(beat_p) / FPS)


def _sure(probability: np.ndarray) -> np.ndarray:
    """The likeliest frame of each stretch where a beat is more likely than not; of two closer
    than a beat can be (at dbn.MAX_BPM), the likelier."""
    above = np.concatenate([[0], (probability > 0.5).astype(np.int8), [0]])
    edges = np.flatnonzero(np.diff(above)).reshape(-1, 2)
    closest = 60 * FPS / dbn.MAX_BPM
    peaks: list[int] = []
    for a, b in edges:
        peak = a + int(np.argmax(probability[a:b]))
        if peaks and peak - peaks[-1] < closest:
            if probability[peak] > probability[peaks[-1]]:
                peaks[-1] = peak
            continue
        peaks.append(peak)
    return np.array(peaks, np.intp)


def _likely(logits: np.ndarray) -> np.ndarray:
    probability = np.exp(-np.logaddexp(0.0, -logits.astype(np.float64)))
    result: np.ndarray = probability * (1 - EPSILON) + EPSILON / 2
    return result
