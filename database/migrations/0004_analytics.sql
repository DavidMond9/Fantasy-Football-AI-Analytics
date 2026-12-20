-- PostgreSQL 15+. Private, live projections. Always filter by space and year.
-- Security invoker also requires readers to have access to the underlying snapshots.
create or replace view league_iq.fantasy_teams with (security_invoker=true) as
select s.space, s.year, (t->>'id')::int roster_id, nullif(t->>'manager','') manager_id,
       t->>'name' team_name, (t->>'wins')::int wins, (t->>'losses')::int losses,
       (t->>'ties')::int ties, (t->>'points')::numeric points_for
from league_iq.seasons s cross join lateral jsonb_array_elements(s.payload::jsonb->'teams') t;

create or replace view league_iq.fantasy_managers with (security_invoker=true) as
select space, manager_id, min(year) first_year, max(year) last_year, count(distinct year) seasons
from league_iq.fantasy_teams where manager_id is not null group by space, manager_id;

-- One team-week per row. Preserve unpaired games and avoid inferring opponents for byes.
create or replace view league_iq.fantasy_matchups with (security_invoker=true) as
select space, year, week, roster_id, matchup, points, playoff,
       case when paired then (roster_sum - roster_id)::int end opponent_id,
       case when paired and scored = 2 then total - points end points_against
from (
    select g.*, matchup is not null and count(*) over m = 2
           and min(roster_id) over m <> max(roster_id) over m as paired,
           sum(roster_id) over m as roster_sum, count(points) over m as scored, sum(points) over m as total
    from league_iq.weekly_scores g
    window m as (partition by space, year, week, playoff, matchup)
) w;

create or replace view league_iq.fantasy_lineups with (security_invoker=true) as
select s.space, s.year, (g->>'week')::int week, (g->>'team')::int roster_id,
       (g->>'matchup')::int matchup, (g->>'playoff')::boolean playoff,
       p->>'player' player_id, p->>'name' player_name, d.player_positions->>(p->>'player') as position,
       side.started, case when side.started then p->>'slot' else 'BN' end slot,
       (p->>'points')::numeric points
from league_iq.seasons s
cross join lateral jsonb_to_record(s.payload::jsonb) as d(games jsonb, player_positions jsonb)
cross join lateral jsonb_array_elements(d.games) g
cross join lateral (values (true, g->'starters'), (false, g->'bench')) side(started, players)
cross join lateral jsonb_array_elements(nullif(side.players,'null'::jsonb)) p;

-- Observations only. No ownership inferred between weeks or for absent players.
create or replace view league_iq.fantasy_roster_history with (security_invoker=true) as
select space, year, week, roster_id, player_id, started, playoff from league_iq.fantasy_lineups;

create or replace view league_iq.fantasy_draft_picks with (security_invoker=true) as
select s.space, s.year, p->>'draft' draft_id, p->>'kind' draft_type,
       (p->>'pick')::int pick_number, (p->>'round')::int draft_round,
       (p->>'team')::int roster_id, p->>'player' player_id, p->>'name' player_name,
       d.player_positions->>(p->>'player') as position, (p->>'keeper')::boolean keeper
from league_iq.seasons s
cross join lateral jsonb_to_record(s.payload::jsonb) as d(picks jsonb, player_positions jsonb)
cross join lateral jsonb_array_elements(d.picks) p;

create or replace view league_iq.fantasy_keepers with (security_invoker=true) as
select * from league_iq.fantasy_draft_picks where keeper;

create or replace view league_iq.fantasy_transactions with (security_invoker=true) as
select s.space, s.year, (tx->>'week')::int week, tx->>'id' transaction_id,
       tx->>'type' kind, (tx->>'bid')::numeric bid,
       array(select jsonb_array_elements_text(nullif(tx->'teams','null'::jsonb))::int) roster_ids,
       nullif(tx->'adds','null'::jsonb) adds, nullif(tx->'drops','null'::jsonb) drops,
       nullif(tx->'picks','null'::jsonb) picks
from league_iq.seasons s cross join lateral jsonb_array_elements(s.payload::jsonb->'transactions') tx;

create or replace view league_iq.fantasy_trades with (security_invoker=true) as
select space, year, week, transaction_id, roster_ids from league_iq.fantasy_transactions where kind='trade';

-- One row per transferred player or draft pick. Unspecified endpoints remain null.
create or replace view league_iq.fantasy_trade_assets with (security_invoker=true) as
select t.space, t.year, t.week, t.transaction_id, assets.*
from league_iq.fantasy_transactions t
cross join lateral (
    select 'player'::text asset_type, id player_id, (t.drops->>id)::int from_roster_id,
           (t.adds->>id)::int to_roster_id, null::int draft_year, null::int draft_round,
           null::int original_roster_id
    from jsonb_object_keys(coalesce(t.adds,'{}'::jsonb) || coalesce(t.drops,'{}'::jsonb)) id
    union all
    select 'pick', null, (p->>'previous_owner_id')::int, (p->>'owner_id')::int,
           (p->>'season')::int, (p->>'round')::int, (p->>'roster_id')::int
    from jsonb_array_elements(t.picks) p
) assets
where t.kind='trade';

-- A bid belongs to the transaction, not to each player. Free agents are separate.
create or replace view league_iq.fantasy_waivers with (security_invoker=true) as
select space, year, week, transaction_id, roster_ids, bid,
       array(select jsonb_object_keys(adds)) added_players,
       array(select jsonb_object_keys(drops)) dropped_players
from league_iq.fantasy_transactions where kind='waiver';
