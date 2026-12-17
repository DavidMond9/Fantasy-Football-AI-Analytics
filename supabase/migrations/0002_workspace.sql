-- Server-only storage. Never expose this schema through PostgREST.
create schema if not exists league_iq;
revoke all on schema league_iq from public;
set search_path to league_iq;
create table accounts (id text primary key, username text unique not null, password_hash text not null);
create table sessions (digest text primary key, account text references accounts, expires bigint not null);
create table spaces (id text primary key, owner text references accounts, source text not null,
  external_id text not null, name text not null, updated bigint not null,
  unique(owner, source, external_id));
create table members (space text references spaces, account text references accounts, primary key(space,account));
create table invites (digest text primary key, space text references spaces, expires bigint not null);
create table seasons (space text references spaces, year integer not null, external_id text not null,
  payload text not null, primary key(space,year));
create table messages (id text primary key, space text, account text, created bigint not null,
  question text not null, answer text not null, foreign key(space,account) references members);
create index private_history on messages(space,account,created);
reset search_path;
