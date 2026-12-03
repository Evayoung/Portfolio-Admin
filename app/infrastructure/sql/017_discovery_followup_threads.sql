-- Link follow-up discovery rounds to their parent discovery request.
alter table public.client_discovery_requests
  add column if not exists parent_discovery_id uuid references public.client_discovery_requests(id) on delete set null,
  add column if not exists round_number integer not null default 1;

do $$
begin
  if not exists (
    select 1 from pg_constraint
    where conname = 'client_discovery_round_number_check'
      and conrelid = 'public.client_discovery_requests'::regclass
  ) then
    alter table public.client_discovery_requests
      add constraint client_discovery_round_number_check
      check (round_number >= 1);
  end if;
end;
$$;

create index if not exists idx_client_discovery_parent
on public.client_discovery_requests (parent_discovery_id, created_at asc);
