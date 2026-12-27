-- A goal is any event that moves the running score by one.
-- Counting event types instead would include missed penalties: the source
-- labels scored and missed penalties the same way.

CREATE TABLE score_changes AS
SELECT
    match_id, event_no, minute, home_score, away_score,
    home_score - lag(home_score, 1, 0) OVER w AS home_step,
    away_score - lag(away_score, 1, 0) OVER w AS away_step
FROM events
WHERE home_score IS NOT NULL
WINDOW w AS (PARTITION BY match_id ORDER BY event_no);

CREATE TABLE goals AS
SELECT match_id, event_no, minute, CASE WHEN home_step = 1 THEN 'home' ELSE 'away' END AS team
FROM score_changes;
