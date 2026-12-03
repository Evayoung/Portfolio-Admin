-- Add structured brief framing (purpose, intro greeting, closing note) to client discovery requests.
-- Safe to run multiple times; existing records default to empty strings.
alter table public.client_discovery_requests
  add column if not exists purpose text not null default '',
  add column if not exists intro_note text not null default '',
  add column if not exists closing_note text not null default '';
