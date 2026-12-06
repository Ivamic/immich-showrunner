# SPDX-License-Identifier: AGPL-3.0-or-later
"""The dynamic Bayesian network for beats and bars, on made-up probabilities: a steady beat, a
waltz, a tempo that drifts, a beat the network missed, silence before and after. Agreement with
madmom itself was checked on the music set (see the journal), not here: madmom is no dependency."""

import numpy as np
import pytest

from showrunner.slideshow.dbn import THRESHOLD, decode

FPS = 50.0


def likely(beats: np.ndarray, firsts: np.ndarray, frames: int) -> np.ndarray:
    """Probabilities the way Beat This! hands them over: column 0 a beat that is not the first of
    its bar, column 1 a first beat; a little spread around each."""
    result = np.full((frames, 2), 0.005)
    for at, first in zip(beats, firsts, strict=True):
        for offset, value in ((-1, 0.3), (0, 0.9), (1, 0.3)):
            if 0 <= at + offset < frames:
                result[at + offset] = (0.005, value) if first else (value, 0.005)
    return result


def test_a_steady_beat_in_four() -> None:
    beats = np.arange(10, 1500, 25)  # 120 a minute
    found = decode(likely(beats, np.arange(len(beats)) % 4 == 0, 1500), FPS)
    assert found.meter == 4
    np.testing.assert_array_equal(found.beats, beats)
    np.testing.assert_array_equal(found.numbers, np.arange(len(beats)) % 4 + 1)


def test_a_waltz_is_in_three() -> None:
    beats = np.arange(5, 1500, 30)  # 100 a minute
    found = decode(likely(beats, np.arange(len(beats)) % 3 == 0, 1500), FPS)
    assert found.meter == 3
    np.testing.assert_array_equal(found.beats, beats)
    assert set(found.numbers[::3]) == {1}


def test_a_tempo_that_drifts_is_followed_bar_by_bar() -> None:
    # From 60 to 90 a minute and back over a minute and a half: every bar still has three beats.
    beats = [10.0]
    while beats[-1] < 4400:
        tempo = 75 - 15 * np.cos(2 * np.pi * beats[-1] / 4500)
        beats.append(beats[-1] + 60 * FPS / tempo)
    at = np.round(beats[:-1]).astype(int)
    found = decode(likely(at, np.arange(len(at)) % 3 == 0, 4500), FPS)
    assert found.meter == 3
    assert np.abs(found.beats - at).max() <= 1
    firsts = found.beats[found.numbers == 1]
    assert len(firsts) == len(at[::3])


def test_a_missed_beat_is_put_back_and_the_bars_go_on() -> None:
    beats = np.arange(10, 2000, 25)
    firsts = np.arange(len(beats)) % 4 == 0
    probabilities = likely(beats, firsts, 2000)
    probabilities[beats[41] - 1 : beats[41] + 2] = 0.005  # the network heard nothing there
    found = decode(probabilities, FPS)
    assert found.meter == 4
    assert abs(int(found.beats[41]) - int(beats[41])) <= 2
    np.testing.assert_array_equal(found.beats[found.numbers == 1], beats[firsts])


def test_silence_before_and_after_is_left_out() -> None:
    beats = np.arange(300, 1200, 25)
    found = decode(likely(beats, np.arange(len(beats)) % 4 == 0, 1600), FPS)
    np.testing.assert_array_equal(found.beats, beats)
    nothing = decode(np.full((500, 2), THRESHOLD / 2), FPS)
    assert len(nothing.beats) == 0


@pytest.mark.parametrize("transition_lambda", [10.0, 30.0, 100.0])
def test_the_steadiness_may_be_set(transition_lambda: float) -> None:
    beats = np.arange(10, 1500, 25)
    probabilities = likely(beats, np.arange(len(beats)) % 4 == 0, 1500)
    found = decode(probabilities, FPS, transition_lambda=transition_lambda)
    np.testing.assert_array_equal(found.beats, beats)


def test_a_slow_beat_is_heard_as_slow_as_it_is() -> None:
    # 35 a minute, as the network hears a nocturne: not made into 70 by a floor of 55.
    beats = np.arange(10, 4000, 86)
    found = decode(likely(beats, np.arange(len(beats)) % 4 == 0, 4000), FPS)
    assert np.abs(found.beats - beats).max() <= 1
    assert len(found.beats) == len(beats)
