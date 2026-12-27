-- One row per match, then one row per event.
-- Every field is read as text first, so odd values can be handled on purpose.

CREATE TABLE raw_matches AS
WITH files AS (
    SELECT
        *,
        regexp_extract(filename, '([^/\\]+)-(\d{4})-\d{4}\.json$', 1)      AS league,
        regexp_extract(filename, '-(\d{4})-\d{4}\.json$', 1)::INT          AS season
    FROM read_json(
        getvariable('raw_files'),
        filename = true,
        columns = {
            home: 'VARCHAR', away: 'VARCHAR', date: 'DATE', GH: 'INT', GA: 'INT',
            incident: 'STRUCT(incidents STRUCT(
                team VARCHAR, "minute" VARCHAR, incident_type VARCHAR, player_name VARCHAR,
                assist_player_name VARCHAR, player_in VARCHAR, player_out VARCHAR,
                card_reason VARCHAR, home_score VARCHAR, away_score VARCHAR)[])'
        }
    )
)
SELECT
    row_number() OVER (ORDER BY league, season, date, home, away) AS match_id,
    league, season, date, home, away,
    GH AS home_goals,
    GA AS away_goals,
    incident.incidents AS incidents
FROM files
-- the same fixture on the same day is a repeat
QUALIFY row_number() OVER (PARTITION BY league, date, home, away ORDER BY season) = 1;

-- Minutes look like 42' or 90+3'. Added time is counted in the last minute of
-- its half, so 45+2' is 45 and 90+3' is 90.
CREATE TABLE events AS
SELECT
    match_id,
    event_no,
    e.team,
    TRY_CAST(regexp_extract(e.minute, '^(\d+)', 1) AS INT) AS minute,
    e.incident_type AS type,
    e.player_name   AS player,
    e.assist_player_name AS assist,
    e.player_in, e.player_out, e.card_reason,
    TRY_CAST(e.home_score AS INT) AS home_score,
    TRY_CAST(e.away_score AS INT) AS away_score
FROM (
    SELECT match_id, unnest(incidents) AS e, generate_subscripts(incidents, 1) AS event_no
    FROM raw_matches
);
