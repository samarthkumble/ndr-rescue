"""Background work, run every few minutes by a scheduler that calls /api/jobs/tick.

Each tick does a little of everything and stops in time: finish waiting TMS writes,
send reminders, bring in new failed deliveries, contact the newest ones first.
"""
import time
from datetime import timedelta

from psycopg.types.json import Jsonb

from . import agent, config, dates, db, ingest, simulate
from .replies import say
from .tms import TmsClient, TmsRejected, TmsUnavailable

CONTACT_FROM, CONTACT_UNTIL = 8, 21                         # we do not message people at night (IST)


def awake(now=None):
    return CONTACT_FROM <= (now or dates.now_ist()).hour < CONTACT_UNTIL


def tick(budget_s=45, contact_limit=None):
    stop_at = time.monotonic() + budget_s
    tenant = ingest.main_tenant()
    key = db.one("select api_key from tenants where id=%s", tenant)["api_key"]
    client = TmsClient(key, background=True, deadline_s=20)
    out = {"writes": finish_writes(stop_at), "reminders": send_reminders() if awake() else 0}
    try:
        # Customers first: reading the feed can wait, the 30-minute promise cannot.
        limit = contact_limit or config.CONTACTS_PER_TICK
        out["contacted"] = contact_new(tenant, client, stop_at, limit)
        out["new_ndrs"] = sync(tenant, client, stop_at)
        out["contacted"] += contact_new(tenant, client, stop_at, limit - out["contacted"])
        if config.SIMULATED_SHARE:
            simulate.assign()
            out["simulated_messages"] = simulate.speak(stop_at, client)
    except TmsUnavailable as e:
        out["tms"] = str(e)
    out["cleaned"] = forget_test_keys()
    db.run("insert into settings (key, value) values ('last_tick', %s) on conflict (key) do update set value=excluded.value",
           Jsonb({"at": dates.now_ist().isoformat(), **out}))
    return out


def finish_writes(stop_at):
    """Writes the customer confirmed but the TMS never answered."""
    n = 0
    rows = db.all_("""select distinct c.id, c.updated_at from writes w join conversations c on c.id=w.conversation_id
                      where w.status='pending' and w.created_at < now() - interval '20 seconds' order by c.updated_at limit 10""")
    for row in rows:
        if time.monotonic() > stop_at:
            break
        conv = agent.lease(row["id"])
        if conv is None:
            continue
        t = agent.load_turn(conv, background=True)
        agent.flush(t)
        stuck = db.one("select max(tries) n from writes where conversation_id=%s and status='pending'", row["id"])["n"]
        if stuck:
            t.replies = []                                 # still waiting: we already told the customer once
            if stuck >= 5 and not t.c["attention"]:
                t.attention("The TMS has not accepted this change after 5 tries")
        if t.c["stage"] == "opted_out":
            t.replies = []
        agent.save(t)
        n += not stuck
    return n


def send_reminders(now=None):
    """One reminder. If there is still no answer, the desk takes over. Never a second reminder."""
    now, sent = now or dates.now_ist(), 0
    rows = db.all_("""select c.id, c.reminders_sent from conversations c left join ndrs n on n.tenant_id=c.tenant_id and n.ndr_id=c.ndr_id
                      left join brands b on b.brand=n.brand
                      where c.stage in ('open','confirming','needs_slot') and c.source <> 'eval' and coalesce(c.asked,'') <> 'waiting_tms'
                        and c.updated_at < %s - make_interval(mins => coalesce(b.reminder_minutes, %s)) order by c.updated_at limit 25""",
                   now, config.DEFAULT_REMINDER_MINUTES)
    for row in rows:
        conv = agent.lease(row["id"])
        if conv is None:
            continue
        remind(agent.load_turn(conv, now, background=True))
        sent += 1
    return sent


def remind(t):
    if agent.is_opted_out(t.c["tenant_id"], t.ndr, t.c["source"]):     # they said STOP on another order meanwhile
        t.set(stage="opted_out", outcome="opt_out")
        t.event("not_contacted", "Customer opted out on another order", "system")
        return agent.save(t)
    if t.c["reminders_sent"] == 0:
        last = db.one("select text from messages where conversation_id=%s and sender='agent' order by id desc limit 1", t.c["id"])
        t.replies = [say("reminder", t.c["lang"], **t.facts())]
        if t.c["first_reply_at"] and last:
            t.replies.append(last["text"])                 # repeat the open question
        t.set(reminders_sent=1)
        t.event("reminder_sent")
    else:
        t.set(stage="human", outcome=t.c["outcome"] or "no_reply")
        t.attention("No reply after one reminder: call the customer")
    agent.save(t)


def sync(tenant, client, stop_at):
    """Read the NDR feed page by page and remember where we stopped, so a slow TMS only delays us.
    The webhook tells us sooner, but it drops events, so this poll is what we rely on."""
    row = db.one("select value from settings where key='next_page'")
    page, new = (row["value"] if row else 1), 0
    for _ in range(6):
        if time.monotonic() > stop_at:
            break
        data = client.ndr_page(page)
        new += sum(ingest.save_ndr(tenant, n) for n in data["data"])
        page = data.get("next_page") or 1
        db.run("insert into settings (key, value) values ('next_page', %s) on conflict (key) do update set value=excluded.value", Jsonb(page))
        if page == 1:
            break
    return new


def contact_new(tenant, client, stop_at, limit, now=None):
    now, n = now or dates.now_ist(), 0
    if not awake(now) or limit <= 0:
        return 0
    # Failures since we went live are promised a message within 30 minutes: always first, no daily limit.
    # The backlog from before that is worked off slowly, so a new pilot does not flood the desk.
    live_since = db.one("select created_at from tenants where id=%s", tenant)["created_at"]
    waiting = """select n.* from ndrs n where n.tenant_id=%s and n.attempted_at > %s and n.attempted_at {} %s and not exists
                 (select 1 from conversations c where c.tenant_id=n.tenant_id and c.ndr_id=n.ndr_id and c.source <> 'eval')
                 order by n.attempted_at {} limit %s"""
    week = now - timedelta(days=7)
    rows = db.all_(waiting.format(">=", "asc"), tenant, week, live_since, limit)
    today = db.one("""select count(*) n from conversations c join ndrs n on n.tenant_id=c.tenant_id and n.ndr_id=c.ndr_id
                      where c.source <> 'eval' and c.tenant_id=%s and c.contacted_at >= %s and n.attempted_at < %s""",
                   tenant, now.replace(hour=0, minute=0, second=0, microsecond=0), live_since)["n"]
    room = min(limit - len(rows), config.CONTACTS_PER_DAY - today)
    if room > 0:
        rows += db.all_(waiting.format("<", "desc"), tenant, week, live_since, room)
    for ndr in rows:
        if time.monotonic() > stop_at:
            break
        try:
            agent.start(tenant, ndr, "live", client, now)
            n += 1
        except TmsRejected:
            continue
    return n


def forget_test_keys():
    """Keys that testers send us are deleted a day after their last use."""
    rows = db.all_("""update tenants t set api_key='' where label='eval' and api_key <> '' and created_at < now() - interval '1 day'
                      and not exists (select 1 from conversations c where c.tenant_id=t.id and c.updated_at > now() - interval '1 day') returning id""")
    return len(rows)
