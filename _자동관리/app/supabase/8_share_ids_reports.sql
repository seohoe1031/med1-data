-- 공유 앱 계정: ID(영어) 로그인 + 오류 제보 (2026-12-20, share/neuro1 부터)
--  · apps.js 에 qid: true 인 앱은 이름(한글) 대신 ID(영어 소문자·숫자·_ 3~16자) + PW(영어·숫자·기호 4~64자). 한글 이름 계정(psy2 등)도 그대로 됨
--  · 오류 제보: 공유 앱 문제 아래 「⚠ 오류 제보」 → share_reports. 관리자만 본다(허브 「앱 링크」 👥). 한 계정 하루 30건까지
create or replace function public.share_login(p_app text, p_name text, p_pw text, p_device text) returns jsonb
language plpgsql security definer set search_path = public, extensions as $$
declare
  v_app text := left(btrim(coalesce(p_app, '')), 40);
  v_name text := btrim(coalesce(p_name, ''));
  v_dev text := left(btrim(coalesce(p_device, '')), 40);
  a public.share_accounts;
  v_new boolean := false;
  v_tok text;
begin
  if v_app !~ '^share/[a-z0-9_-]+$' then return jsonb_build_object('status', 'bad'); end if;
  if v_name ~ '^[A-Za-z0-9_]+$' then v_name := lower(v_name); end if;
  if v_name !~ '^[가-힣]{2,4}$' and v_name !~ '^[a-z0-9_]{3,16}$' then return jsonb_build_object('status', 'bad_name'); end if;
  if length(coalesce(p_pw, '')) < 4 or length(p_pw) > 64 then return jsonb_build_object('status', 'bad_pw'); end if;
  if v_name ~ '^[a-z0-9_]+$' and p_pw !~ '^[!-~]+$' then return jsonb_build_object('status', 'bad_pw'); end if;
  if public.share_blocked(v_app, v_name, v_dev) then return jsonb_build_object('status', 'blocked'); end if;
  select * into a from public.share_accounts where app = v_app and name = v_name for update;
  if a.name is null then
    insert into public.share_accounts (app, name, pw_hash) values (v_app, v_name, crypt(p_pw, gen_salt('bf', 8)));
    v_new := true;
  elsif a.pw_hash is null then
    update public.share_accounts set pw_hash = crypt(p_pw, gen_salt('bf', 8)), fails = 0, last_at = now() where app = v_app and name = v_name;
    v_new := true;
  else
    if a.fails >= 8 and a.fail_at > now() - interval '10 minutes' then return jsonb_build_object('status', 'locked'); end if;
    if crypt(p_pw, a.pw_hash) <> a.pw_hash then
      update public.share_accounts set fails = case when fail_at > now() - interval '10 minutes' then fails + 1 else 1 end, fail_at = now()
        where app = v_app and name = v_name;
      return jsonb_build_object('status', 'wrong_pw');
    end if;
    update public.share_accounts set fails = 0, last_at = now() where app = v_app and name = v_name;
  end if;
  v_tok := encode(gen_random_bytes(24), 'hex');
  insert into public.share_sessions (token, app, name) values (v_tok, v_app, v_name);
  if v_dev <> '' then
    insert into public.visits (app, device, name) values (v_app, v_dev, v_name)
    on conflict (app, device) do update set name = excluded.name, last_at = now(),
      n = public.visits.n + case when public.visits.last_at < now() - interval '30 minutes' then 1 else 0 end;
  end if;
  return jsonb_build_object('status', 'ok', 'token', v_tok, 'name', v_name, 'created', v_new);
end $$;


create table if not exists public.share_reports (
  id         bigserial primary key,
  app        text not null,
  name       text not null,
  kind       text not null,
  q          text,
  info       text,
  body       text,
  done       boolean not null default false,
  created_at timestamptz not null default now()
);
create index if not exists share_reports_app on public.share_reports (app, created_at desc);
alter table public.share_reports enable row level security;
revoke all on public.share_reports from public, anon, authenticated;
grant select, update, delete on public.share_reports to authenticated;
grant usage on sequence public.share_reports_id_seq to authenticated;
drop policy if exists "share_reports owner" on public.share_reports;
create policy "share_reports owner" on public.share_reports for all to authenticated
  using (public.my_role() = 'owner') with check (public.my_role() = 'owner');

create or replace function public.share_report(p_token text, p_kind text, p_q text, p_info text, p_body text) returns void
language plpgsql security definer set search_path = public as $$
declare s public.share_sessions;
begin
  s := public.share_who(p_token);
  if s.token is null then raise exception 'not_signed_in' using errcode = '28000'; end if;
  if length(btrim(coalesce(p_kind, ''))) = 0 then raise exception 'bad_kind'; end if;
  if (select count(*) from public.share_reports where app = s.app and name = s.name and created_at > now() - interval '1 day') >= 30 then
    raise exception 'limit' using errcode = '53400';
  end if;
  insert into public.share_reports (app, name, kind, q, info, body)
  values (s.app, s.name, left(p_kind, 40), left(coalesce(p_q, ''), 80), left(coalesce(p_info, ''), 300), left(coalesce(p_body, ''), 1000));
end $$;
revoke all on function public.share_report(text, text, text, text, text) from public;
grant execute on function public.share_report(text, text, text, text, text) to anon, authenticated;
