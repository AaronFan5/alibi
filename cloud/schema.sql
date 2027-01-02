-- Alibi cloud runs (proof of concept).
-- Paste all of this into Supabase: SQL Editor -> New query -> Run.
-- Safe to run again: it only adds what is missing.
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

-- No direct access to the table from the API.
alter table public.runs enable row level security;
revoke all on public.runs from anon, authenticated;

-- Add one run. Returns its id.
-- Limits, so someone with the public key can't flood the database (the free plan holds 500 MB):
--   * one run is at most about 2 MB, and its review data at most 256 KB
--   * each project: at most 30 runs an hour and 200 a day; only its newest 500 runs are kept
--   * everyone together: at most 120 runs an hour and 600 a day
--   * nothing is added once the database is over 400 MB
create or replace function public.alibi_add_run(p jsonb) returns uuid
language plpgsql security definer set search_path = public as $$
declare new_id uuid; k text := coalesce(p->>'project_key', '');
begin
  if length(k) < 24 or length(k) > 100 then
    raise exception 'project key must be 24 to 100 characters';
  end if;
  if length(coalesce(p->'review', '{}'::jsonb)::text) > 262144 then
    raise exception 'review is too big (over 256 KB)';
  end if;
  if (select count(*) from runs where project_key = k and created_at > now() - interval '1 hour') >= 30
     or (select count(*) from runs where project_key = k and created_at > now() - interval '1 day') >= 200 then
    raise exception 'too many runs from this project, try again later';
  end if;
  if (select count(*) from runs where created_at > now() - interval '1 hour') >= 120
     or (select count(*) from runs where created_at > now() - interval '1 day') >= 600 then
    raise exception 'the cloud is busy, try again later';
  end if;
  if pg_database_size(current_database()) > 400 * 1024 * 1024 then
    raise exception 'the cloud is full';
  end if;
  insert into runs (project_key, project, task, verdict, top_flag, host, panel, summary, review, html)
  values (k, left(coalesce(p->>'project', ''), 200), left(coalesce(p->>'task', ''), 2000),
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
  where length(alibi_list_runs.project_key) >= 24 and r.project_key = alibi_list_runs.project_key
  order by r.created_at desc
  limit least(greatest(max_rows, 1), 1000)
$$;

-- One run's review page and summary.
create or replace function public.alibi_get_run(project_key text, run_id uuid)
returns table (html text, summary text, review jsonb)
language sql stable security definer set search_path = public as $$
  select r.html, r.summary, r.review from runs r
  where length(alibi_get_run.project_key) >= 24 and r.project_key = alibi_get_run.project_key and r.id = run_id
$$;

-- Delete one run. Needs the project's key, like reading it.
create or replace function public.alibi_delete_run(project_key text, run_id uuid)
returns int
language sql volatile security definer set search_path = public as $$
  with d as (delete from runs r
    where length(alibi_delete_run.project_key) >= 24 and r.project_key = alibi_delete_run.project_key and r.id = run_id
    returning 1)
  select count(*)::int from d
$$;

revoke all on function public.alibi_add_run(jsonb) from public;
revoke all on function public.alibi_list_runs(text, int) from public;
revoke all on function public.alibi_get_run(text, uuid) from public;
revoke all on function public.alibi_delete_run(text, uuid) from public;
grant execute on function public.alibi_add_run(jsonb) to anon, authenticated;
grant execute on function public.alibi_list_runs(text, int) to anon, authenticated;
grant execute on function public.alibi_get_run(text, uuid) to anon, authenticated;
grant execute on function public.alibi_delete_run(text, uuid) to anon, authenticated;
