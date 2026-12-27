"""What happens after a sending-off, compared with similar matches at the same minute.

Each match with a sending-off is compared with matches that reached the same
minute with no card, the same score and a similar gap in team strength. The
clock, the scoreline and the quality of the sides are then the same in both
groups, and what is left is much closer to the effect of the card itself.
"""

from dataclasses import dataclass

import duckdb
import numpy as np
from scipy import sparse

NEVER = 999          # minute used for matches with no sending-off
LAST_CARD = 80       # later cards leave too little time to measure anything
LAG = 2              # skip the penalty or free kick the card came with
MAX_MARGIN = 3       # leads of three or more are grouped together
STRENGTH_BANDS = 5
CELLS = (2 * MAX_MARGIN + 1) * STRENGTH_BANDS


@dataclass
class Matches:
    home_by: np.ndarray     # [match, minute] home goals up to and including that minute
    away_by: np.ndarray
    red_minute: np.ndarray  # first sending-off, or NEVER
    red_home: np.ndarray    # True when the home side lost the player
    red_kind: np.ndarray
    second_red: np.ndarray  # next sending-off for either side, or NEVER
    strength: np.ndarray    # band 0 (away side much stronger) to 4 (home side much stronger)


@dataclass
class Comparison:
    """One row per match with a card. Column 0 is the estimate, the rest are resamples."""

    match: np.ndarray
    observed: dict
    expected: dict
    weight: np.ndarray


def load(db_path):
    con = duckdb.connect(str(db_path), read_only=True)
    matches = con.sql("SELECT match_id, strength_gap FROM matches WHERE strength_gap IS NOT NULL ORDER BY 1").df()
    goals = con.sql("SELECT match_id, minute, team FROM goals").df()
    reds = con.sql("""
        SELECT match_id, card_no, minute, team, kind FROM sendings_off WHERE card_no <= 2 ORDER BY 1, 2
    """).df()
    con.close()
    return prepare(matches, goals, reds)


def prepare(matches, goals, reds):
    ids = matches.match_id.to_numpy()
    n = len(ids)
    row = {match_id: i for i, match_id in enumerate(ids)}

    def goals_by_minute(team):
        g = goals[(goals.team == team) & goals.match_id.isin(row)]
        counts = np.zeros((n, 91), int)
        np.add.at(counts, (g.match_id.map(row).to_numpy(int), g.minute.to_numpy(int)), 1)
        return counts.cumsum(axis=1)

    red_minute, second_red = np.full(n, NEVER), np.full(n, NEVER)
    red_home, red_kind = np.zeros(n, bool), np.full(n, "", object)
    reds = reds[reds.match_id.isin(row)]
    first = reds[reds.card_no == 1]
    i = first.match_id.map(row).to_numpy(int)
    red_minute[i], red_home[i], red_kind[i] = first.minute, first.team == "home", first.kind
    second = reds[reds.card_no == 2]
    second_red[second.match_id.map(row).to_numpy(int)] = second.minute

    gap = matches.strength_gap.to_numpy(float)
    edges = np.quantile(gap, np.linspace(0, 1, STRENGTH_BANDS + 1)[1:-1])
    return Matches(goals_by_minute("home"), goals_by_minute("away"), red_minute, red_home, red_kind,
                   second_red, np.digitize(gap, edges))


def resample_weights(n, reps, seed=0):
    """How often each match is drawn in each bootstrap resample. Column 0 is the real data."""
    rng = np.random.default_rng(seed)
    draws = [np.bincount(rng.integers(0, n, n), minlength=n) for _ in range(reps)]
    return np.column_stack([np.ones(n), *draws]).astype(float)


def points(own, other):
    return np.where(own > other, 3, np.where(own == other, 1, 0))


def compare(m, weights, start=LAG, end=None):
    """Compare goals from `start` to `end` minutes after the card. `end=None` is full time.

    Negative values look at the minutes before the card.
    """
    parts = []
    diff = m.home_by - m.away_by
    for card in range(1, LAST_CARD + 1):
        opens = card + start
        if end is None and card <= 45:
            opens = min(opens, 45)      # stay in the first half, so second-half goals all count
        closes = 90 if end is None else card + end
        if opens < 0 or closes > 90 or closes <= opens:
            continue

        known = max(opens, card)        # what has happened by the time both groups are fixed
        treated = np.flatnonzero((m.red_minute == card) & (m.second_red > known))
        controls = np.flatnonzero(m.red_minute > known)
        margin = np.clip(diff[:, opens], -MAX_MARGIN, MAX_MARGIN) + MAX_MARGIN
        cell = margin * STRENGTH_BANDS + m.strength

        in_cell = sparse.csr_array((np.ones(len(controls)), (cell[controls], np.arange(len(controls)))),
                                   shape=(CELLS, len(controls)))
        control_weight = weights[controls]
        total = in_cell @ control_weight
        treated = treated[total[cell[treated]].min(axis=1) > 0]
        if not len(treated):
            continue

        home = m.red_home[treated]
        observed, expected = {}, {}

        def add(name, if_home, if_away):
            """`if_home` is the outcome when the home side is the one with ten men."""
            observed[name] = np.where(home, if_home[treated], if_away[treated])
            means = []
            for outcome in (if_home, if_away):
                scaled = in_cell * outcome[controls][None, :]
                with np.errstate(invalid="ignore"):
                    means.append((scaled @ control_weight / total)[cell[treated]])
            expected[name] = np.where(home[:, None], *means)

        home_goals = m.home_by[:, closes] - m.home_by[:, opens]
        away_goals = m.away_by[:, closes] - m.away_by[:, opens]
        add("ten", home_goals, away_goals)
        add("eleven", away_goals, home_goals)
        if end is None:
            home_end, away_end = m.home_by[:, 90], m.away_by[:, 90]
            add("ten_points", points(home_end, away_end), points(away_end, home_end))
            add("eleven_points", points(away_end, home_end), points(home_end, away_end))
        parts.append((treated, observed, expected))

    match = np.concatenate([p[0] for p in parts])
    names = parts[0][1]
    return Comparison(
        match,
        {k: np.concatenate([p[1][k] for p in parts]) for k in names},
        {k: np.concatenate([p[2][k] for p in parts]) for k in names},
        weights[match],
    )


def interval(values):
    """Estimate with a 95% bootstrap interval."""
    return float(values[0]), *(float(v) for v in np.percentile(values[1:], [2.5, 97.5]))


def summarise(c, keep=slice(None)):
    """Goal ratios (actual / expected) and points gained or lost, for the chosen rows."""
    w = c.weight[keep]
    seen = {k: (w * v[keep][:, None]).sum(0) for k, v in c.observed.items()}
    usual = {k: (w * v[keep]).sum(0) for k, v in c.expected.items()}
    cards = w.sum(0)
    out = {
        "cards": int(cards[0]),
        "ten_men": interval(seen["ten"] / usual["ten"]),
        "opponents": interval(seen["eleven"] / usual["eleven"]),
        "both_sides": interval((seen["ten"] + seen["eleven"]) / (usual["ten"] + usual["eleven"])),
        "extra_goals": interval((seen["ten"] + seen["eleven"] - usual["ten"] - usual["eleven"]) / cards),
    }
    if "ten_points" in seen:
        out["ten_men_points"] = interval((seen["ten_points"] - usual["ten_points"]) / cards)
        out["opponents_points"] = interval((seen["eleven_points"] - usual["eleven_points"]) / cards)
        out["usual_points"] = float(usual["ten_points"][0] / cards[0])
        out["actual_points"] = float(seen["ten_points"][0] / cards[0])
    return out


def before_and_after(m):
    """The simple comparison: goals per minute after the card over goals per minute before it.

    Returns the ratio in matches with a card, and the ratio in matches without one
    when they are cut at the same minutes.
    """
    total = m.home_by + m.away_by
    carded = np.flatnonzero(m.red_minute < 90)
    cut = m.red_minute[carded]
    clean = total[m.red_minute == NEVER].mean(axis=0)

    def ratio(before, after):
        return (after.sum() / (90 - cut).sum()) / (before.sum() / cut.sum())

    before = total[carded, cut]
    return ratio(before, total[carded, 90] - before), ratio(clean[cut], clean[90] - clean[cut])
