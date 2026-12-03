-- Private, one-time client project discovery links.
-- Separate from public booking/contact submissions and client proposals.

create table if not exists public.client_discovery_requests (
    id uuid primary key default gen_random_uuid(),
    public_token text not null unique,
    client_name text not null,
    client_email text not null,
    company text not null default '',
    project_title text not null,
    track text not null default 'general'
        check (track in ('general', 'fintech', 'other')),
    status text not null default 'active'
        check (status in ('active', 'submitted', 'closed')),
    answers jsonb not null default '{}'::jsonb
        check (jsonb_typeof(answers) = 'object'),
    expires_at timestamptz not null,
    submitted_at timestamptz,
    reviewed_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint client_discovery_submitted_state_check
        check ((status = 'submitted') = (submitted_at is not null))
);

create index if not exists idx_client_discovery_created
on public.client_discovery_requests (created_at desc);

create index if not exists idx_client_discovery_status_created
on public.client_discovery_requests (status, created_at desc);

drop trigger if exists set_client_discovery_updated_at on public.client_discovery_requests;
create trigger set_client_discovery_updated_at
before update on public.client_discovery_requests
for each row execute function public.set_updated_at();

alter table public.client_discovery_requests enable row level security;
revoke all on public.client_discovery_requests from public, anon, authenticated;
grant all on public.client_discovery_requests to service_role;

drop policy if exists "Service role manages client discovery requests" on public.client_discovery_requests;
create policy "Service role manages client discovery requests"
on public.client_discovery_requests
for all
to service_role
using (true)
with check (true);

-- A distributed token-scoped limit remains effective across serverless workers.
-- Only keyed hashes of link tokens are stored; raw bearer tokens are not.
create table if not exists public.client_discovery_rate_limits (
    token_hash text not null,
    window_start timestamptz not null,
    attempts integer not null default 0 check (attempts >= 0),
    primary key (token_hash, window_start)
);

alter table public.client_discovery_rate_limits enable row level security;
revoke all on public.client_discovery_rate_limits from public, anon, authenticated;
grant all on public.client_discovery_rate_limits to service_role;
drop policy if exists "Service role manages discovery rate limits" on public.client_discovery_rate_limits;
create policy "Service role manages discovery rate limits"
on public.client_discovery_rate_limits
for all
to service_role
using (true)
with check (true);

create or replace function public.consume_client_discovery_rate_limit(
    p_token_hash text,
    p_window_start timestamptz,
    p_limit integer default 8
)
returns boolean
language plpgsql
security definer
set search_path = public
as $$
declare
    request_count integer;
begin
    if length(p_token_hash) <> 64 or p_limit < 1 or p_limit > 20 then
        return false;
    end if;

    insert into public.client_discovery_rate_limits (token_hash, window_start, attempts)
    values (p_token_hash, p_window_start, 1)
    on conflict (token_hash, window_start)
    do update set attempts = client_discovery_rate_limits.attempts + 1
    returning attempts into request_count;

    if request_count = 1 then
        delete from public.client_discovery_rate_limits
        where window_start < now() - interval '2 days';
    end if;

    return request_count <= p_limit;
end;
$$;

revoke all on function public.consume_client_discovery_rate_limit(text, timestamptz, integer) from public, anon, authenticated;
grant execute on function public.consume_client_discovery_rate_limit(text, timestamptz, integer) to service_role;
