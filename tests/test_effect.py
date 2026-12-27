"""Check the matched comparison on simulated matches where the answer is known."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import effect  # noqa: E402


def simulate(ten=1.0, eleven=1.0, n=40_000, seed=1):
    """Matches where goals get likelier late on, and a card changes scoring by known amounts."""
    rng = np.random.default_rng(seed)
    rate = np.linspace(0.010, 0.022, 90)
    red = np.where(rng.random(n) < 0.35, rng.integers(20, 80, n), effect.NEVER)
    red_home = rng.random(n) < 0.5
    after = np.arange(1, 91)[None, :] > red[:, None]
    home_factor = np.where(after, np.where(red_home, ten, eleven)[:, None], 1.0)
    away_factor = np.where(after, np.where(red_home, eleven, ten)[:, None], 1.0)
    tables = []
    for team, factor in (("home", home_factor), ("away", away_factor)):
        i, minute = np.nonzero(rng.random((n, 90)) < rate * factor)
        tables.append(pd.DataFrame({"match_id": i, "minute": minute + 1, "team": team}))
    reds = pd.DataFrame({"match_id": np.arange(n), "card_no": 1, "minute": red,
                         "team": np.where(red_home, "home", "away"), "kind": "straight red"})
    matches = pd.DataFrame({"match_id": np.arange(n), "strength_gap": rng.normal(size=n)})
    return effect.prepare(matches, pd.concat(tables), reds[red < effect.NEVER])


def result(m, **window):
    weights = effect.resample_weights(len(m.strength), 0)
    c = effect.compare(m, weights, **window)
    seen = {k: v.sum() for k, v in c.observed.items()}
    usual = {k: v[:, 0].sum() for k, v in c.expected.items()}
    return {k: seen[k] / usual[k] for k in seen}


def test_finds_no_effect_when_there_is_none_but_the_simple_comparison_does():
    m = simulate()
    ratios = result(m)
    assert ratios["ten"] == pytest.approx(1, abs=0.04)
    assert ratios["eleven"] == pytest.approx(1, abs=0.04)
    with_card, without_card = effect.before_and_after(m)
    assert with_card > 1.2 and without_card == pytest.approx(with_card, abs=0.06)


def test_recovers_a_known_effect_and_leaves_the_minutes_before_alone():
    m = simulate(ten=0.6, eleven=1.5)
    ratios = result(m)
    assert ratios["ten"] == pytest.approx(0.6, abs=0.04)
    assert ratios["eleven"] == pytest.approx(1.5, abs=0.06)
    before = result(m, start=-16, end=-1)
    assert before["ten"] == pytest.approx(1, abs=0.06)
    assert before["eleven"] == pytest.approx(1, abs=0.06)


def tiny(goals, reds, n=3, gaps=0.0):
    matches = pd.DataFrame({"match_id": range(n), "strength_gap": gaps})
    return effect.prepare(matches, pd.DataFrame(goals, columns=["match_id", "minute", "team"]),
                          pd.DataFrame(reds, columns=["match_id", "card_no", "minute", "team", "kind"]))


def test_worked_example():
    # Match 0: away side sent off at 50, then the home side score at 70 and win.
    # Match 1: no card, away side score at 80. Match 2: led 1-0 at 52, so it is not comparable.
    m = tiny([(0, 70, "home"), (1, 80, "away"), (2, 10, "home")], [(0, 1, 50, "away", "straight red")])
    c = effect.compare(m, effect.resample_weights(3, 0))
    assert c.match.tolist() == [0]
    assert {k: v.tolist() for k, v in c.observed.items()} == {
        "ten": [0], "eleven": [1], "ten_points": [0], "eleven_points": [3]}
    assert {k: v.tolist() for k, v in c.expected.items()} == {
        "ten": [[1]], "eleven": [[0]], "ten_points": [[3]], "eleven_points": [[0]]}


def test_quick_second_card_is_left_out():
    m = tiny([], [(0, 1, 50, "away", "straight red"),
                  (1, 1, 50, "home", "straight red"), (1, 2, 51, "away", "straight red")])
    assert effect.compare(m, effect.resample_weights(3, 0)).match.tolist() == [0]


def test_only_compares_sides_with_a_similar_strength_gap():
    # Matches 0 and 1 are close in strength. Match 9 is not, and its late goal must not count.
    m = tiny([(9, 80, "home")], [(0, 1, 50, "away", "straight red")], n=10, gaps=range(10))
    c = effect.compare(m, effect.resample_weights(10, 0))
    assert c.expected["eleven"].tolist() == [[0]]


def test_first_half_card_counts_every_second_half_goal():
    m = tiny([(0, 46, "home")], [(0, 1, 45, "away", "straight red")])
    c = effect.compare(m, effect.resample_weights(3, 0))
    assert c.observed["eleven"].tolist() == [1]
