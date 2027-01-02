-- Alibi cloud runs (proof of concept).
-- Paste all of this into Supabase: SQL Editor -> New query -> Run.
-- Safe to run again: it only adds what is missing.
--
-- You must be signed in (Sign in with GitHub, turned on under Authentication -> Providers)
-- to use any of these functions, and the limits below count per person.
--
-- Each project gets its own secret project key (Alibi makes one the first time
-- it saves a run from that project). Alibi passes it to three functions, and the
-- functions only add or show runs for that key. The table itself is closed to
-- the API, so the publishable key alone can't read or change anything.
-- Sharing a project's runs later = giving someone that project's key.

-- An earlier version called the key column "team".
do $$ begin
  if exists (select 1 from information_schema.columns
             where table_schema = 'public' and table_name = 'runs' and column_name = 'team') then
    alter table public.runs rename column team to project_key;
  end if;
end $$;
drop function if exists public.alibi_list_runs(text, int);
drop function if exists public.alibi_get_run(text, uuid);
drop index if exists public.runs_team_created;

create table if not exists public.runs (
  id          uuid primary key default gen_random_uuid(),
  created_at  timestamptz not null default now(),
  project_key text not null check (length(project_key) >= 24),
  project     text not null default '',
  task        text not null default '',
  verdict     text not null default '',
  top_flag    text not null default '',
  host        text not null default '',
  panel       text not null default '',
  summary     text not null default '',
  review      jsonb not null default '{}'::jsonb,
  html        text not null default ''
);
create index if not exists runs_key_created on public.runs (project_key, created_at desc);
alter table public.runs add column if not exists user_id uuid;
create index if not exists runs_user_created on public.runs (user_id, created_at desc);

-- No direct access to the table from the API.
alter table public.runs enable row level security;
revoke all on public.runs from anon, authenticated;

-- True only for someone signed in with GitHub. An email sign-up doesn't count, so even if the
-- Email provider is left on, nobody can get in with a throwaway address.
create or replace function public.alibi_signed_in() returns boolean
language sql stable set search_path = public as $$
  select auth.uid() is not null and coalesce(auth.jwt() -> 'app_metadata' ->> 'provider', '') = 'github';
$$;

-- A do-nothing call that works without signing in. The keep-alive job on GitHub uses it so the
-- free Supabase project isn't paused for inactivity. It reads and returns nothing about any run.
create or replace function public.alibi_ping() returns int
language sql stable set search_path = public as $$ select 1; $$;
grant execute on function public.alibi_ping() to anon, authenticated;

-- Add one run. Returns its id.
-- Limits, so someone with the public key can't flood the database (the free plan holds 500 MB):
--   * one run is at most about 2 MB, and its review data at most 256 KB
--   * you must be signed in
--   * each person: at most 30 runs an hour and 200 a day; each project keeps only its newest 500 runs
--   * everyone together: at most 120 runs an hour and 600 a day
--   * nothing is added once the database is over 400 MB
create or replace function public.alibi_add_run(p jsonb) returns uuid
language plpgsql security definer set search_path = public as $$
declare new_id uuid; k text := coalesce(p->>'project_key', ''); me uuid := auth.uid();
begin
  if not alibi_signed_in() then
    raise exception 'sign in with GitHub first';
  end if;
  if length(k) < 24 or length(k) > 100 then
    raise exception 'project key must be 24 to 100 characters';
  end if;
  if length(coalesce(p->'review', '{}'::jsonb)::text) > 262144 then
    raise exception 'review is too big (over 256 KB)';
  end if;
  if (select count(*) from runs where user_id = me and created_at > now() - interval '1 hour') >= 30
     or (select count(*) from runs where user_id = me and created_at > now() - interval '1 day') >= 200 then
    raise exception 'too many runs from you today, try again later';
  end if;
  if (select count(*) from runs where created_at > now() - interval '1 hour') >= 120
     or (select count(*) from runs where created_at > now() - interval '1 day') >= 600 then
    raise exception 'the cloud is busy, try again later';
  end if;
  if pg_database_size(current_database()) > 400 * 1024 * 1024 then
    raise exception 'the cloud is full';
  end if;
  insert into runs (user_id, project_key, project, task, verdict, top_flag, host, panel, summary, review, html)
  values (me, k, left(coalesce(p->>'project', ''), 200), left(coalesce(p->>'task', ''), 2000),
          left(coalesce(p->>'verdict', ''), 40), left(coalesce(p->>'top_flag', ''), 1000),
          left(coalesce(p->>'host', ''), 40), left(coalesce(p->>'panel', ''), 500),
          left(coalesce(p->>'summary', ''), 20000), coalesce(p->'review', '{}'::jsonb),
          left(coalesce(p->>'html', ''), 2000000))
  returning id into new_id;
  delete from runs where project_key = k and id in
    (select id from runs where project_key = k order by created_at desc offset 500);
  return new_id;
end $$;

-- List a project's runs, newest first (without the big columns).
create or replace function public.alibi_list_runs(project_key text, max_rows int default 500)
returns table (id uuid, created_at timestamptz, project text, task text, verdict text,
               top_flag text, host text, panel text)
language sql stable security definer set search_path = public as $$
  select r.id, r.created_at, r.project, r.task, r.verdict, r.top_flag, r.host, r.panel
  from runs r
  where alibi_signed_in() and length(alibi_list_runs.project_key) >= 24 and r.project_key = alibi_list_runs.project_key
  order by r.created_at desc
  limit least(greatest(max_rows, 1), 1000)
$$;

-- One run's review page and summary.
create or replace function public.alibi_get_run(project_key text, run_id uuid)
returns table (html text, summary text, review jsonb)
language sql stable security definer set search_path = public as $$
  select r.html, r.summary, r.review from runs r
  where alibi_signed_in() and length(alibi_get_run.project_key) >= 24 and r.project_key = alibi_get_run.project_key and r.id = run_id
$$;

-- Delete one run. Needs the project's key, like reading it.
create or replace function public.alibi_delete_run(project_key text, run_id uuid)
returns int
language sql volatile security definer set search_path = public as $$
  with d as (delete from runs r
    where alibi_signed_in() and length(alibi_delete_run.project_key) >= 24 and r.project_key = alibi_delete_run.project_key and r.id = run_id
    returning 1)
  select count(*)::int from d
$$;

revoke all on function public.alibi_add_run(jsonb) from public;
revoke all on function public.alibi_list_runs(text, int) from public;
revoke all on function public.alibi_get_run(text, uuid) from public;
revoke all on function public.alibi_delete_run(text, uuid) from public;
revoke all on function public.alibi_add_run(jsonb) from anon;
grant execute on function public.alibi_add_run(jsonb) to authenticated;
revoke all on function public.alibi_list_runs(text, int) from anon;
grant execute on function public.alibi_list_runs(text, int) to authenticated;
revoke all on function public.alibi_get_run(text, uuid) from anon;
grant execute on function public.alibi_get_run(text, uuid) to authenticated;
revoke all on function public.alibi_delete_run(text, uuid) from anon;
grant execute on function public.alibi_delete_run(text, uuid) to authenticated;
