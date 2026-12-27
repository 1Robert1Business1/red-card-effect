-- Keep a match only when its events add up to its final score.

CREATE TABLE match_checks AS
WITH goal_checks AS (
    SELECT
        match_id,
        count(*) FILTER (WHERE home_step = 1 AND away_step = 0) AS home_goals,
        count(*) FILTER (WHERE home_step = 0 AND away_step = 1) AS away_goals,
        bool_or(home_step + away_step <> 1 OR least(home_step, away_step) <> 0) AS bad_step,
        bool_or(minute IS NULL OR minute NOT BETWEEN 1 AND 90) AS bad_minute
    FROM score_changes GROUP BY 1
),
card_checks AS (
    SELECT match_id, bool_or(minute IS NULL OR minute NOT BETWEEN 1 AND 90) AS bad_minute
    FROM sendings_off GROUP BY 1
)
SELECT
    m.match_id,
    CASE
        WHEN m.home_goals IS NULL OR m.away_goals IS NULL THEN 'no final score'
        WHEN coalesce(g.bad_step, false)
          OR coalesce(g.home_goals, 0) <> m.home_goals
          OR coalesce(g.away_goals, 0) <> m.away_goals THEN 'goals do not add up to the score'
        WHEN coalesce(g.bad_minute, false) OR coalesce(c.bad_minute, false) THEN 'extra time, or a goal or card with no minute'
        ELSE 'used'
    END AS status
FROM raw_matches m
LEFT JOIN goal_checks g USING (match_id)
LEFT JOIN card_checks c USING (match_id);

-- Strength gap: how much better the home side's average goal difference was than
-- the away side's, over their other matches that season. Leaving the match itself
-- out stops its own result from feeding in.
CREATE TABLE matches AS
WITH used AS (
    SELECT m.* EXCLUDE (incidents) FROM raw_matches m JOIN match_checks c USING (match_id) WHERE c.status = 'used'
),
team_rows AS (
    SELECT match_id, league, season, home AS team, 'home' AS side, home_goals - away_goals AS diff FROM used
    UNION ALL
    SELECT match_id, league, season, away, 'away', away_goals - home_goals FROM used
),
form AS (
    SELECT
        match_id, side,
        (sum(diff) OVER season_rows - diff) / nullif(count(*) OVER season_rows - 1, 0) AS other_matches_diff
    FROM team_rows
    WINDOW season_rows AS (PARTITION BY league, season, team)
)
SELECT u.*, h.other_matches_diff - a.other_matches_diff AS strength_gap
FROM used u
JOIN form h ON h.match_id = u.match_id AND h.side = 'home'
JOIN form a ON a.match_id = u.match_id AND a.side = 'away';
