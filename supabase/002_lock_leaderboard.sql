-- مقفول: الترتيب العام مطلّعش user_id ولا أي عمود مربوط بالـauth.
-- اسم العرض + النقط بس، والترتيب الشخصي بيتجاب من الدالة my_rank() اللي بتشوف auth.uid().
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
