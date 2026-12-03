-- Run after 014_client_discovery.sql. Each row should report true.
select
  to_regclass('public.client_discovery_requests') is not null as discovery_table_exists,
  to_regclass('public.client_discovery_rate_limits') is not null as rate_limit_table_exists,
  exists (
    select 1 from pg_proc p
    join pg_namespace n on n.oid = p.pronamespace
    where n.nspname = 'public'
      and p.proname = 'consume_client_discovery_rate_limit'
  ) as rate_limit_function_exists,
  coalesce((
    select relrowsecurity from pg_class
    where oid = 'public.client_discovery_requests'::regclass
  ), false) as discovery_rls_enabled,
  has_table_privilege('anon', 'public.client_discovery_requests', 'SELECT') as anon_can_read_discovery,
  has_table_privilege('anon', 'public.client_discovery_requests', 'INSERT') as anon_can_insert_discovery,
  has_function_privilege('anon', 'public.consume_client_discovery_rate_limit(text,timestamp with time zone,integer)', 'EXECUTE') as anon_can_consume_rate_limit;

-- Expected: both tables and the function exist, RLS is enabled, and all three
-- anon privilege results are false. The service-role key remains server-only.
