-- From 2009-10 the source stops marking second yellows as red cards, so a
-- sending-off is a red card OR a player's second yellow in the same match.

-- Everyone seen scoring, assisting or being substituted in each league. Managers
-- never are. Kept per league because names are short: "Conte A." is a manager in
-- England and a player elsewhere.
CREATE TABLE known_players AS
WITH named AS (
    SELECT match_id, unnest([CASE WHEN home_score IS NOT NULL THEN player END, assist, player_in, player_out]) AS name
    FROM events
)
SELECT DISTINCT league, name
FROM named JOIN raw_matches USING (match_id)
WHERE name IS NOT NULL;

CREATE TABLE cards AS
WITH yellows AS (
    SELECT *, row_number() OVER (PARTITION BY match_id, team, player ORDER BY event_no) AS yellow_no
    FROM events
    WHERE type = 'Yellow Card' AND player IS NOT NULL
),
candidates AS (
    SELECT match_id, event_no, minute, team, player, card_reason, 'straight red' AS kind
    FROM events WHERE type = 'Red Card'
    UNION ALL
    SELECT match_id, event_no, minute, team, player, card_reason, 'second yellow'
    FROM yellows WHERE yellow_no = 2
)
SELECT
    c.*,
    CASE
        -- Team officials can be carded from 2019-20. They show up as names never
        -- seen playing in that league, with no foul given as the reason.
        WHEN m.season >= 2019
             AND NOT EXISTS (SELECT 1 FROM known_players k WHERE k.league = m.league AND k.name = c.player)
             AND coalesce(c.card_reason, 'Unsportsmanlike conduct') = 'Unsportsmanlike conduct'
            THEN 'team official'
        -- Already substituted, so the side does not lose a player.
        WHEN EXISTS (
            SELECT 1 FROM events s
            WHERE s.match_id = c.match_id AND s.team = c.team
              AND s.player_out = c.player AND s.event_no < c.event_no)
            THEN 'already substituted'
        ELSE 'player on the pitch'
    END AS who
FROM candidates c
JOIN raw_matches m USING (match_id);

CREATE TABLE sendings_off AS
SELECT
    match_id, event_no, minute, team, player, kind,
    row_number() OVER (PARTITION BY match_id ORDER BY event_no) AS card_no
FROM cards
WHERE who = 'player on the pitch';
