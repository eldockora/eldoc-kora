-- Mahmoud Sayed Kora -- predictions schema (Supabase, free plan)
-- Tables: profiles, fixtures, predictions. Public read for fixtures + leaderboard,
-- own-rows-only for predictions, all writes for predictions before kickoff.

create extension if not exists pgcrypto;

-- ---------- profiles ----------
create table if not exists public.profiles (
  id           uuid primary key references auth.users(id) on delete cascade,
  display_name text not null check (char_length(btrim(display_name)) between 2 and 40),
  created_at   timestamptz not null default now()
);
alter table public.profiles enable row level security;

drop policy if exists profiles_select on public.profiles;
create policy profiles_select on public.profiles
  for select to authenticated using (true);

drop policy if exists profiles_insert on public.profiles;
create policy profiles_insert on public.profiles
  for insert to authenticated with check (auth.uid() = id);

drop policy if exists profiles_update on public.profiles;
create policy profiles_update on public.profiles
  for update to authenticated using (auth.uid() = id) with check (auth.uid() = id);

-- ---------- fixtures (synced from API-Football by the GitHub Action) ----------
create table if not exists public.fixtures (
  fixture_id bigint primary key,
  kickoff    timestamptz not null,
  league     text,
  home_name  text not null,
  away_name  text not null,
  home_logo  text,
  away_logo  text,
  status     text not null default 'NS',
  home_goals int,
  away_goals int,
  updated_at timestamptz not null default now()
);
create index if not exists fixtures_kickoff_idx on public.fixtures (kickoff);
alter table public.fixtures enable row level security;

drop policy if exists fixtures_select on public.fixtures;
create policy fixtures_select on public.fixtures
  for select to anon, authenticated using (true);

-- ---------- predictions ----------
create table if not exists public.predictions (
  id         uuid primary key default gen_random_uuid(),
  user_id    uuid not null references public.profiles(id) on delete cascade,
  fixture_id bigint not null references public.fixtures(fixture_id) on delete cascade,
  home_goals int not null check (home_goals between 0 and 20),
  away_goals int not null check (away_goals between 0 and 20),
  points     int,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  scored_at  timestamptz,
  unique (user_id, fixture_id)
);
create index if not exists predictions_user_idx on public.predictions (user_id);
create index if not exists predictions_fixture_idx on public.predictions (fixture_id);
alter table public.predictions enable row level security;

drop policy if exists predictions_select on public.predictions;
create policy predictions_select on public.predictions
  for select to authenticated using (auth.uid() = user_id);

drop policy if exists predictions_insert on public.predictions;
create policy predictions_insert on public.predictions
  for insert to authenticated with check (
    auth.uid() = user_id
    and exists (
      select 1 from public.fixtures f
      where f.fixture_id = predictions.fixture_id
        and f.status = 'NS'
        and f.kickoff > now()
    )
  );

drop policy if exists predictions_update on public.predictions;
create policy predictions_update on public.predictions
  for update to authenticated using (
    auth.uid() = user_id
    and exists (
      select 1 from public.fixtures f
      where f.fixture_id = predictions.fixture_id
        and f.status = 'NS'
        and f.kickoff > now()
    )
  ) with check (
    auth.uid() = user_id
    and exists (
      select 1 from public.fixtures f
      where f.fixture_id = predictions.fixture_id
        and f.status = 'NS'
        and f.kickoff > now()
    )
  );

drop policy if exists predictions_delete on public.predictions;
create policy predictions_delete on public.predictions
  for delete to authenticated using (auth.uid() = user_id);

-- ---------- helpers ----------
create or replace function public.touch_updated_at()
returns trigger language plpgsql as $$
begin
  new.updated_at = now();
  return new;
end $$;

drop trigger if exists predictions_touch on public.predictions;
create trigger predictions_touch before update on public.predictions
  for each row execute function public.touch_updated_at();

create or replace function public.handle_new_user()
returns trigger language plpgsql security definer set search_path = public as $$
begin
  insert into public.profiles (id, display_name)
  values (
    new.id,
    coalesce(
      nullif(btrim(new.raw_user_meta_data->>'display_name'), ''),
      nullif(btrim(split_part(coalesce(new.email, ''), '@', 1)), ''),
      'لاعب'
    )
  )
  on conflict (id) do nothing;
  return new;
end $$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users
  for each row execute function public.handle_new_user();

-- ---------- leaderboard (public: display_name + total_points ONLY) ----------
-- الـview مابتطلّعش user_id ولا أي حاجة مربوطة بالـauth: اسم العرض والنقط بس.
drop view if exists public.leaderboard;
create view public.leaderboard as
select
  p.display_name,
  coalesce(sum(pr.points), 0)::int as total_points
from public.profiles p
left join public.predictions pr on pr.user_id = p.id
group by p.id, p.display_name;

revoke all on public.leaderboard from anon, authenticated;
grant select on public.leaderboard to anon, authenticated;

-- ترتيب صاحب الطلب: الدالة بتشوف auth.uid() وبترجّع رقم الترتيب بس (من غير ما تكشف user_id).
create or replace function public.my_rank()
returns jsonb language sql security definer set search_path = public as $$
  with scores as (
    select p.id, coalesce(sum(pr.points), 0)::int as pts
    from public.profiles p
    left join public.predictions pr on pr.user_id = p.id
    group by p.id
  ), me as (
    select coalesce((select pts from scores where id = auth.uid()), 0) as pts
  )
  select jsonb_build_object(
    'total_points', (select pts from me),
    'rank', (select count(*) + 1 from scores where pts > (select pts from me)),
    'players', (select count(*) from scores)
  );
$$;
revoke all on function public.my_rank() from public, anon;
grant execute on function public.my_rank() to authenticated;
grant select on public.fixtures to anon, authenticated;
grant select, insert, update, delete on public.predictions to authenticated;
grant select, insert, update on public.profiles to authenticated;

-- ---------- RPCs used by the GitHub Action (service_role only) ----------
create or replace function public.sync_fixtures(payload jsonb)
returns int language plpgsql security definer set search_path = public as $$
declare n int;
begin
  insert into public.fixtures as f
    (fixture_id, kickoff, league, home_name, away_name, home_logo, away_logo, status, home_goals, away_goals, updated_at)
  select
    (e->>'fixture_id')::bigint,
    (e->>'kickoff')::timestamptz,
    e->>'league',
    e->>'home_name',
    e->>'away_name',
    e->>'home_logo',
    e->>'away_logo',
    coalesce(e->>'status', 'NS'),
    nullif(e->>'home_goals', '')::int,
    nullif(e->>'away_goals', '')::int,
    now()
  from jsonb_array_elements(payload) e
  on conflict (fixture_id) do update set
    kickoff    = excluded.kickoff,
    league     = excluded.league,
    home_name  = excluded.home_name,
    away_name  = excluded.away_name,
    home_logo  = excluded.home_logo,
    away_logo  = excluded.away_logo,
    status     = excluded.status,
    home_goals = excluded.home_goals,
    away_goals = excluded.away_goals,
    updated_at = now();
  get diagnostics n = row_count;
  return n;
end $$;

create or replace function public.score_predictions()
returns jsonb language plpgsql security definer set search_path = public as $$
declare v_scored int; v_exact int; v_result int; v_wrong int;
begin
  update public.predictions pr
     set points = case
           when pr.home_goals = f.home_goals and pr.away_goals = f.away_goals then 7
           when sign(pr.home_goals - pr.away_goals) = sign(f.home_goals - f.away_goals) then 3
           else 0
         end,
         scored_at = now()
    from public.fixtures f
   where f.fixture_id = pr.fixture_id
     and f.status in ('FT', 'AET', 'PEN')
     and f.home_goals is not null
     and f.away_goals is not null;

  select count(*),
         count(*) filter (where points = 7),
         count(*) filter (where points = 3),
         count(*) filter (where points = 0)
    into v_scored, v_exact, v_result, v_wrong
    from public.predictions where points is not null;

  return jsonb_build_object('scored', v_scored, 'exact', v_exact, 'result', v_result, 'wrong', v_wrong);
end $$;

revoke all on function public.sync_fixtures(jsonb) from public;
revoke all on function public.score_predictions() from public;
grant execute on function public.sync_fixtures(jsonb) to service_role;
grant execute on function public.score_predictions() to service_role;
