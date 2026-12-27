"""Build a tiny database from made-up matches and check each cleaning rule."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from build_db import build  # noqa: E402


def goal(team, minute, score, player="Scorer A.", kind="Goal"):
    home, away = score
    return {"team": team, "minute": minute, "incident_type": kind, "player_name": player,
            "home_score": str(home), "away_score": str(away)}


def card(team, minute, player, kind="Yellow Card", reason=None):
    event = {"team": team, "minute": minute, "incident_type": kind, "player_name": player}
    return event | ({"card_reason": reason} if reason else {})


def sub(team, minute, on, off):
    return {"team": team, "minute": minute, "incident_type": "Substitution", "player_in": on, "player_out": off}


def match(home, events, score, date="2022-08-06", away="visitors"):
    return {"league": "x", "home": home, "away": away, "date": date, "GH": score[0], "GA": score[1],
            "incident": {"incidents": events}}


MATCHES = {
    "england_premier-league-2022-2023": [
        match("missed-penalty", [
            goal("home", "10'", (1, 0), kind="Penalty Awarded"),
            {"team": "home", "minute": "60'", "incident_type": "Penalty Awarded", "player_name": "Scorer A."},
            goal("away", "90+4'", (1, 1), kind="Own goal"),
        ], (1, 1)),
        match("two-yellows", [
            card("home", "30'", "Booked B."), card("away", "31'", "Booked B."),
            card("home", "45+2'", "Booked B.", reason="Foul"),
        ], (0, 0)),
        match("manager", [
            card("home", "50'", "Manager M.", "Red Card"),
            card("away", "55'", "Keeper K.", "Red Card", "Handling"),
        ], (0, 0)),
        match("substituted", [
            sub("home", "60'", "Fresh F.", "Tired T."),
            card("home", "70'", "Tired T.", "Red Card", "Foul"),
            card("home", "80'", "Fresh F.", "Red Card", "Unsportsmanlike conduct"),
        ], (0, 0)),
        match("wrong-score", [goal("home", "5'", (1, 0))], (2, 0)),
        match("repeat", [], (0, 0)),
        match("repeat", [], (0, 0)),
        match("no-minute", [goal("home", "", (1, 0))], (1, 0)),
        match("extra-time", [goal("home", "105'", (1, 0))], (1, 0)),
    ],
    "italien_serie-a-2016-2017": [
        # Same name as the manager above, but in another league.
        match("elsewhere", [sub("home", "60'", "Manager M.", "Other O.")], (0, 0), "2016-08-20"),
        match("before-2019", [card("home", "50'", "Unknown U.", "Red Card")], (0, 0), "2016-08-21"),
    ],
    # Three sides who all meet once: a beat b 3-0, b beat c 1-0, a drew c 0-0.
    "spanien_la-liga-2020-2021": [
        match("a", [goal("home", f"{i}0'", (i, 0)) for i in (1, 2, 3)], (3, 0), "2020-09-01", "b"),
        match("b", [goal("home", "10'", (1, 0))], (1, 0), "2020-09-08", "c"),
        match("a", [], (0, 0), "2020-09-15", "c"),
    ],
}


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    folder = tmp_path_factory.mktemp("raw")
    for name, matches in MATCHES.items():
        (folder / f"{name}.json").write_text(json.dumps(matches))
    return build((folder / "*.json").as_posix(), ":memory:")


def rows(db, table, home, columns):
    return db.sql(f"SELECT {columns} FROM {table} JOIN raw_matches USING (match_id) "
                  f"WHERE home = '{home}' ORDER BY ALL").fetchall()


def test_missed_penalties_are_not_goals_and_added_time_is_minute_90(db):
    assert rows(db, "goals", "missed-penalty", "minute, team") == [(10, "home"), (90, "away")]


def test_second_yellow_is_a_sending_off_only_for_the_same_side_and_player(db):
    assert rows(db, "sendings_off", "two-yellows", "minute, team, kind") == [(45, "home", "second yellow")]


def test_carded_manager_is_left_out_but_a_goalkeeper_is_kept(db):
    assert rows(db, "sendings_off", "manager", "player, card_no") == [("Keeper K.", 1)]


def test_unknown_names_are_players_before_officials_could_be_carded(db):
    assert rows(db, "sendings_off", "before-2019", "player") == [("Unknown U.",)]


def test_card_after_being_substituted_does_not_count(db):
    assert rows(db, "sendings_off", "substituted", "player") == [("Fresh F.",)]


@pytest.mark.parametrize("home, status", [
    ("missed-penalty", "used"),
    ("wrong-score", "goals do not add up to the score"),
    ("no-minute", "extra time, or a goal or card with no minute"),
    ("extra-time", "extra time, or a goal or card with no minute"),
])
def test_match_checks(db, home, status):
    assert rows(db, "match_checks", home, "status") == [(status,)]


def test_repeated_fixture_is_loaded_once(db):
    assert len(rows(db, "match_checks", "repeat", "status")) == 1


def test_strength_gap_leaves_out_the_match_itself(db):
    gaps = db.sql("SELECT home, away, strength_gap FROM matches WHERE season = 2020 ORDER BY ALL").fetchall()
    # a v b: a's other match was 0, b's other match was +1. The 3-0 itself is not used.
    assert gaps == [("a", "b", -1.0), ("a", "c", 4.0), ("b", "c", -3.0)]
