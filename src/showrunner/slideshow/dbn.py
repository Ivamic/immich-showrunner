# SPDX-License-Identifier: AGPL-3.0-or-later
"""Beats and bars from how likely a beat and a first beat of a bar are in each frame: a dynamic
Bayesian network decoded by Viterbi (Böck, Krebs and Widmer, "Joint Beat and Downbeat Tracking
with Recurrent Neural Networks", ISMIR 2016), as madmom's DBNDownBeatTrackingProcessor does it
(BSD, CPJKU), with the settings Beat This! uses it with, but for the slowest tempo: 30 a minute,
not 55, as the network hears the beat of slow pieces (a nocturne) that slowly, and below 55 the
network would be made to hear a beat it does not.

A hidden state is where in the bar the music is and at what tempo: for each beat of the bar and
each beat length from MIN_BPM to MAX_BPM (in whole frames), one state for each frame of that beat.
Within a beat the music only moves on to the next frame; from the last frame of a beat to the
first of the next one the tempo may change, the less likely the more it changes (TRANSITION_LAMBDA:
higher keeps the tempo steadier). The first 1/16 of a beat is where a beat (or a first beat of a
bar) is heard. Bars of 3 and of 4 beats are both tried; the likelier wins, for the whole piece.

The same as madmom's, but decoded knowing that shape: only the first frame of a beat has more
than one way in, so only those choices are kept (a few kilobytes a second of music, not hundreds).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

MIN_BPM, MAX_BPM = 30.0, 215.0
TRANSITION_LAMBDA = 100.0
OBSERVATION_LAMBDA = 16
THRESHOLD = 0.05
"""Only frames from the first to the last where a beat is this likely are decoded."""
METERS = (3, 4)


@dataclass(frozen=True)
class Decoded:
    beats: np.ndarray
    """Frames."""
    numbers: np.ndarray
    """The place of each beat in its bar, from 1."""
    meter: int


class _Bar:
    """The states of a bar of `meter` beats, in madmom's order: beat by beat, within a beat
    length by length, within a length frame by frame."""

    def __init__(self, meter: int, fps: float, transition_lambda: float) -> None:
        lengths = np.arange(round(60 * fps / MAX_BPM), round(60 * fps / MIN_BPM) + 1)
        per_beat = int(lengths.sum())
        self.meter = meter
        self.lengths = lengths
        self.size = per_beat * meter
        starts = np.concatenate([[0], np.cumsum(lengths)[:-1]])
        # first[b, k]: the first state of beat b at length k; last likewise.
        self.first = starts[None, :] + per_beat * np.arange(meter)[:, None]
        self.last = self.first + lengths[None, :] - 1
        position = np.concatenate([np.arange(n) / n for n in lengths])
        self.position = np.concatenate([position + b for b in range(meter)])
        # Where a beat is heard: 0 nothing, 1 a beat, 2 the first beat of the bar.
        self.heard = np.zeros(self.size, np.intp)
        self.heard[self.position % 1 < 1 / OBSERVATION_LAMBDA] = 1
        self.heard[self.position < 1 / OBSERVATION_LAMBDA] = 2
        # From the last frame of a beat at length i to the first of the next at length j.
        ratio = lengths[None, :] / lengths[:, None].astype(float)
        change = np.exp(-transition_lambda * np.abs(ratio - 1))
        change[change <= np.spacing(1)] = 0
        change /= change.sum(axis=1, keepdims=True)
        with np.errstate(divide="ignore"):
            self.log_change = np.log(change)

    def viterbi(self, likely: np.ndarray) -> tuple[np.ndarray, float]:
        """The likeliest states, frame by frame, and how likely they are (log)."""
        frames = len(likely)
        with np.errstate(divide="ignore"):
            heard = np.stack(
                [
                    np.log((1 - likely.sum(axis=1)) / (OBSERVATION_LAMBDA - 1)),
                    np.log(likely[:, 0]),
                    np.log(likely[:, 1]),
                ],
                axis=1,
            )
        score = np.full(self.size, -np.log(self.size))
        came_from = np.empty((frames, self.meter, len(self.lengths)), np.uint8)
        moved = np.empty_like(score)
        for frame in range(frames):
            moved[1:] = score[:-1]
            # The last frames of the beat before each beat (the bar comes round).
            ends = np.roll(score[self.last], 1, axis=0)
            ways = ends[:, :, None] + self.log_change[None, :, :]
            best = ways.argmax(axis=1)
            came_from[frame] = best
            moved[self.first] = np.take_along_axis(ways, best[:, None, :], axis=1)[:, 0, :]
            score = moved + heard[frame, self.heard]
            score[np.isnan(score)] = -np.inf
        state = int(np.argmax(score))
        likelihood = float(score[state])
        path = np.empty(frames, np.intp)
        firsts = {int(s): (b, k) for (b, k), s in np.ndenumerate(self.first)}
        for frame in range(frames - 1, -1, -1):
            path[frame] = state
            if state in firsts:
                beat, length = firsts[state]
                state = int(self.last[(beat - 1) % self.meter, came_from[frame, beat, length]])
            else:
                state -= 1
        return path, likelihood


def decode(
    likely: np.ndarray,
    fps: float,
    *,
    transition_lambda: float = TRANSITION_LAMBDA,
    meters: Sequence[int] = METERS,
) -> Decoded:
    """The beats in `likely` (frames by: a beat that is not the first of a bar, the first of a
    bar, both as probabilities)."""
    above = np.flatnonzero((likely >= THRESHOLD).any(axis=1))
    if not len(above):
        return Decoded(np.zeros(0, np.intp), np.zeros(0, np.intp), max(meters))
    offset = int(above[0])
    likely = likely[offset : above[-1] + 1]
    bars = [_Bar(meter, fps, transition_lambda) for meter in meters]
    found = [bar.viterbi(likely) for bar in bars]
    chosen = int(np.argmax([likelihood for _, likelihood in found]))
    bar, (path, _) = bars[chosen], found[chosen]
    # Each beat at the likeliest frame of the stretch the path hears it in.
    hearing = bar.heard[path] >= 1
    edges = np.flatnonzero(np.diff(hearing.astype(np.int8))) + 1
    if hearing[0]:
        edges = np.concatenate([[0], edges])
    if hearing[-1]:
        edges = np.concatenate([edges, [len(hearing)]])
    beats = np.array(
        [int(np.argmax(likely[a:b])) // 2 + a for a, b in edges.reshape(-1, 2)], np.intp
    )
    numbers = bar.position[path].astype(np.intp) + 1
    return Decoded(beats + offset, numbers[beats], bar.meter)
