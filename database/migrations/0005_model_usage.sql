set local search_path to league_iq;
create table if not exists model_usage (
    id text primary key, request_id text not null, day_utc text not null,
    model text not null, status text not null, latency_ms integer,
    input_tokens integer, cached_tokens integer, output_tokens integer,
    cost_nano_usd bigint
);
create index if not exists usage_day on model_usage(day_utc, model);
revoke all on league_iq.model_usage from public;
