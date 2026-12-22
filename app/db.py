"""Postgres access: one connection pool and the table definitions."""
import secrets
from contextlib import contextmanager

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from . import config

SCHEMA = """
create table if not exists tenants (
  id text primary key,               -- sha256 of the TMS key, so the key never appears in logs
  api_key text not null,
  label text not null,
  created_at timestamptz not null default now()
);
create table if not exists ndrs (
  tenant_id text not null references tenants(id),
  ndr_id text not null,
  awb text not null,
  brand text not null,
  reason_code text not null,
  courier_remark text,
  attempt_no int,
  attempted_at timestamptz,
  cod_amount numeric,
  customer_name text,
  phone text,
  preferred_language text,
  address jsonb not null default '{}',
  items jsonb not null default '[]',
  first_seen_at timestamptz not null default now(),
  primary key (tenant_id, ndr_id)
);
create index if not exists ndrs_awb on ndrs (tenant_id, awb);
create table if not exists conversations (
  id uuid primary key default gen_random_uuid(),
  token text unique not null,        -- goes in the customer's chat link
  tenant_id text not null,
  ndr_id text not null,
  awb text not null,
  source text not null,              -- live | eval | simulated
  lang text not null,
  stage text not null,               -- open | confirming | needs_slot | resolved | closed | human | opted_out
  outcome text,
  plan jsonb not null default '{}',  -- what we will write once the customer says yes
  asked text,                        -- the last thing we asked for
  decision_no int not null default 0,
  reminders_sent int not null default 0,
  human_by text,
  attention text,                    -- why the desk should look at this
  contacted_at timestamptz,
  first_reply_at timestamptz,
  last_customer_at timestamptz,
  resolved_at timestamptz,
  rescued_at timestamptz,            -- set only when a re-attempt is really booked
  busy_until timestamptz,            -- lease: one message is handled at a time
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
-- one conversation per failed delivery; only the test hook may open a second one
create unique index if not exists conv_once on conversations (tenant_id, ndr_id) where source <> 'eval';
create index if not exists conv_updated on conversations (updated_at desc);
create table if not exists messages (
  id bigserial primary key,
  conversation_id uuid not null references conversations(id) on delete cascade,
  sender text not null,              -- agent | customer | human
  text text not null,
  at timestamptz not null default now()
);
create index if not exists messages_conv on messages (conversation_id, id);
create table if not exists events (
  id bigserial primary key,
  tenant_id text not null,
  awb text not null,
  conversation_id uuid,
  actor text not null,               -- agent | customer | human | tms | system
  kind text not null,
  detail text,
  at timestamptz not null default now()
);
create index if not exists events_awb on events (tenant_id, awb, id);
create table if not exists writes (
  id bigserial primary key,
  conversation_id uuid not null references conversations(id) on delete cascade,
  tenant_id text not null,
  awb text not null,
  action text not null,
  payload jsonb not null,
  idem_key text unique not null,     -- same decision, same key, however often we retry
  status text not null default 'pending',   -- pending | done | rejected
  tries int not null default 0,
  last_error text,
  result jsonb,
  created_at timestamptz not null default now(),
  done_at timestamptz
);
create table if not exists opt_outs (
  tenant_id text not null,
  scope text not null,               -- 'phone:<hash>' or 'awb:<awb>'
  at timestamptz not null default now(),
  primary key (tenant_id, scope)
);
create table if not exists tms_calls (
  tenant_id text not null,
  at timestamptz not null default clock_timestamp()
);
create index if not exists tms_calls_t on tms_calls (tenant_id, at);
create table if not exists brands (
  brand text primary key,
  tone text not null default 'friendly',
  allowed_actions jsonb not null default '["reattempt","address","prepaid","rto"]',
  languages jsonb not null default '["en","hinglish","hi","ta"]',
  reminder_minutes int not null default 120
);
create table if not exists llm_calls (
  id bigserial primary key,
  conversation_id uuid,
  model text,
  tokens_in int,
  tokens_out int,
  ms int,
  ok boolean,
  sent text,                         -- the exact masked text we sent, for the legal audit
  at timestamptz not null default now()
);
create table if not exists simulations (  -- pretend customers, see app/simulate.py
  conversation_id uuid primary key references conversations(id) on delete cascade,
  turns jsonb not null,
  extra int not null default 0,
  next_at timestamptz not null
);
alter table conversations add column if not exists visit jsonb;             -- the visit the TMS has now, whoever booked it
alter table conversations add column if not exists looked_at timestamptz;   -- when we last read the shipment
create table if not exists settings (key text primary key, value jsonb not null);
"""
TABLES = ("simulations tenants ndrs conversations messages events writes opt_outs tms_calls "
          "brands llm_calls settings").split()

_pool: ConnectionPool | None = None


def pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        # prepare_threshold=None because Supabase's transaction pooler does not
        # keep prepared statements between transactions.
        _pool = ConnectionPool(config.DATABASE_URL, min_size=0, max_size=6, timeout=15, open=True,
                               check=ConnectionPool.check_connection,
                               kwargs={"row_factory": dict_row, "prepare_threshold": None})
    return _pool


@contextmanager
def tx():
    """One transaction: commits at the end, rolls back on an error."""
    with pool().connection() as conn:
        yield conn


def all_(sql, *args):
    with tx() as c:
        return c.execute(sql, args).fetchall()


def one(sql, *args):
    with tx() as c:
        return c.execute(sql, args).fetchone()


def run(sql, *args):
    with tx() as c:
        c.execute(sql, args)


def init():
    with tx() as c:
        c.execute(SCHEMA)
        for t in TABLES:   # Supabase also exposes tables over a public API; this closes that door
            c.execute(f"alter table {t} enable row level security")


def cron_secret() -> str:
    """Shared by the app and the database scheduler. Made once, kept only in the database."""
    with tx() as c:
        c.execute("insert into settings (key, value) values ('cron_secret', to_jsonb(%s::text)) on conflict do nothing", (secrets.token_urlsafe(24),))
        return c.execute("select value #>> '{}' s from settings where key='cron_secret'").fetchone()["s"]


if __name__ == "__main__":                                  # python -m app.db  creates the tables
    init()
    pool().close()
    print("tables ready")
