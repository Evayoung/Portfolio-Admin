-- Version the exact question set on each discovery link so later template edits
-- never change a link already shared with a client.
alter table public.client_discovery_requests
  add column if not exists questions jsonb not null default '[]'::jsonb;

do $$
begin
  if not exists (
    select 1 from pg_constraint
    where conname = 'client_discovery_questions_array_check'
      and conrelid = 'public.client_discovery_requests'::regclass
  ) then
    alter table public.client_discovery_requests
      add constraint client_discovery_questions_array_check
      check (jsonb_typeof(questions) = 'array');
  end if;
end;
$$;
