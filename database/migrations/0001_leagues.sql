-- Private by default until membership policies are implemented.
create table public.leagues (
  id uuid primary key default gen_random_uuid(),
  name text not null
);

create table public.league_members (
  league_id uuid references public.leagues on delete cascade,
  user_id uuid references auth.users on delete cascade,
  role text not null check (role in ('admin', 'member')),
  primary key (league_id, user_id)
);

create table public.league_seasons (
  league_id uuid references public.leagues on delete cascade,
  season integer not null,
  provider text not null,
  external_id text not null,
  keeper_rules jsonb not null default '{}',
  primary key (league_id, season),
  unique (provider, external_id, season)
);

alter table public.leagues enable row level security;
alter table public.league_members enable row level security;
alter table public.league_seasons enable row level security;
