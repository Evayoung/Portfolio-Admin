-- Run after 015_discovery_question_snapshots.sql. Both results should be true.
select
  exists (
    select 1 from information_schema.columns
    where table_schema = 'public'
      and table_name = 'client_discovery_requests'
      and column_name = 'questions'
      and data_type = 'jsonb'
  ) as questions_column_exists,
  exists (
    select 1 from pg_constraint
    where conname = 'client_discovery_questions_array_check'
      and conrelid = 'public.client_discovery_requests'::regclass
  ) as questions_array_check_exists;
