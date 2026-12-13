-- Run in Supabase SQL Editor
create table if not exists leads (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz default now(),
  name text not null,
  phone text not null,
  course text,
  occupation text,
  lead_source text,
  total_visits int default 1,
  time_spent int default 0,
  pages_per_visit float default 1,
  consent boolean not null default false,
  score int,
  label text,
  reasons jsonb,
  message text,
  status text default 'new'
);

alter table leads enable row level security;
