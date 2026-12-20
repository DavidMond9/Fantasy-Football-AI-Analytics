-- Apply after 0002_workspace.sql. Keep league_iq outside the exposed Data API schemas.
create table if not exists league_iq.nfl_week (
    season integer, player text, week integer, payload text not null,
    primary key(season, player, week)
);
create table if not exists league_iq.refreshed (
    season integer primary key, updated bigint not null
);
create table if not exists league_iq.draft_stats (
    season integer, week integer, player text, stats text not null, source text not null,
    primary key(season, week, player)
);
revoke all on all tables in schema league_iq from public;
-- Queryable, read-only projections of the imported snapshots.
create or replace view league_iq.team_records as
select s.space, s.year, (t->>'id')::integer as roster_id, t->>'name' as team,
       (t->>'wins')::integer as wins, (t->>'losses')::integer as losses,
       (t->>'points')::numeric as points_for
from league_iq.seasons s cross join lateral jsonb_array_elements(s.payload::jsonb->'teams') t;
create or replace view league_iq.weekly_scores as
select s.space, s.year, (g->>'week')::integer as week, (g->>'team')::integer as roster_id,
       (g->>'matchup')::integer as matchup, (g->>'points')::numeric as points,
       (g->>'playoff')::boolean as playoff
from league_iq.seasons s cross join lateral jsonb_array_elements(s.payload::jsonb->'games') g;
