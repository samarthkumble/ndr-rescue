"""What the NDR desk can see and do."""
from datetime import date
from uuid import UUID

from fastapi import APIRouter, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from . import agent, config, dates, db, ingest, jobs, voice
from .replies import LANGS
from .tms import TmsClient, TmsUnavailable

router = APIRouter(prefix="/api/ops")
# Checked 22 Dec 2026, sources in docs/cost.md. Gemini 3.5 Flash-Lite, USD per million tokens. INR is a round assumption.
USD_IN, USD_OUT, INR = 0.30, 2.50, 90.0
WHATSAPP_INR = 0.115 * 1.18                                 # one delivered utility or service message in India, with 18% GST


@router.get("/metrics")
def metrics(source: str = "real"):
    where = SOURCES.get(source, SOURCES["real"])
    m = db.one(f"""select count(*) filter (where contacted_at is not null) contacted,
        count(*) filter (where contacted_at is not null and first_reply_at is not null) replied,
        count(*) filter (where contacted_at is not null and (rescued_at is not null or outcome in ('rto','opt_out','close_politely'))) resolved,
        count(*) filter (where rescued_at is not null) rescued,
        count(*) filter (where stage='human' or attention is not null) needs_desk,
        count(*) filter (where outcome='rto') returned,
        count(*) filter (where stage='needs_slot') half_done,
        count(*) filter (where reminders_sent > 0) reminded,
        percentile_cont(0.5) within group (order by extract(epoch from resolved_at - contacted_at)/60) filter (where resolved_at is not null and contacted_at is not null) minutes_to_resolve
        from conversations c where {where}""")
    ai = db.one(f"""select coalesce(sum(tokens_in),0) i, coalesce(sum(tokens_out),0) o, count(l.*) calls, count(distinct l.conversation_id) chats
                    from llm_calls l join conversations c on c.id=l.conversation_id where {where}""")
    waiting = db.one("select count(*) n from ndrs n join tenants t on t.id=n.tenant_id where t.label='main' and n.attempted_at < t.created_at")["n"]
    fast = db.one("""select count(*) n, count(*) filter (where c.contacted_at <= n.attempted_at + interval '30 minutes') quick
                     from ndrs n join tenants t on t.id=n.tenant_id left join conversations c on c.tenant_id=n.tenant_id and c.ndr_id=n.ndr_id and c.source<>'eval'
                     where t.label='main' and n.attempted_at >= t.created_at and (c.contacted_at is not null or n.attempted_at < now() - interval '30 minutes')
                       and (c.contacted_at <= n.attempted_at + interval '30 minutes' or extract(hour from n.attempted_at at time zone 'Asia/Kolkata') between %s and %s)""", jobs.CONTACT_FROM, jobs.CONTACT_UNTIL - 1)
    ai_inr = (float(ai["i"]) * USD_IN + float(ai["o"]) * USD_OUT) / 1e6 * INR
    sent = db.one(f"select count(*) n from messages x join conversations c on c.id=x.conversation_id where x.sender <> 'customer' and {where}")["n"]
    chat_inr = sent * WHATSAPP_INR
    tick = db.one("select value from settings where key='last_tick'")
    return {**m, "rescued_pct": pct(m["rescued"], m["contacted"]), "replied_pct": pct(m["replied"], m["contacted"]), "resolved_pct": pct(m["resolved"], m["contacted"]),
            "ai_calls": ai["calls"], "ai_chats": ai["chats"], "ai_inr": round(ai_inr, 4), "chat_inr": round(chat_inr, 2),
            "inr_per_rescue": round((ai_inr + chat_inr) / m["rescued"], 2) if m["rescued"] else None,
            "ndrs_in_feed": waiting, "new_failures": fast["n"], "within_30_pct": pct(fast["quick"], fast["n"]), "backlog_per_day": config.CONTACTS_PER_DAY, "last_tick": tick and tick["value"]}


SOURCES = {"real": "c.source='live'", "simulated": "c.source='simulated'", "tests": "c.source='eval'", "all": "c.source<>'eval'"}


def pct(a, b):
    return round(100 * a / b, 1) if b else None


@router.get("/conversations")
def listing(source: str = "all", show: str = "", brand: str = "", reason: str = "", lang: str = "", q: str = "", limit: int = 100):
    sql = f"""select c.id, c.awb, c.lang, c.stage, c.outcome, c.attention, c.human_by, c.source, c.updated_at, c.rescued_at, c.reminders_sent,
                n.brand, n.reason_code, n.customer_name, n.cod_amount, n.attempt_no, n.address->>'city' city,
                (select text from messages m where m.conversation_id=c.id order by id desc limit 1) last_text,
                (select sender from messages m where m.conversation_id=c.id order by id desc limit 1) last_sender
              from conversations c join ndrs n on n.tenant_id=c.tenant_id and n.ndr_id=c.ndr_id where {SOURCES.get(source, SOURCES['all'])}"""
    args = []
    shows = {"desk": "(c.stage='human' or c.attention is not null)", "active": "c.stage in ('open','confirming','needs_slot')",
             "rescued": "c.rescued_at is not null", "returned": "c.outcome='rto'", "silent": "c.first_reply_at is null and c.contacted_at is not null",
             "stopped": "c.stage='opted_out'"}
    if show in shows:
        sql += f" and {shows[show]}"
    for column, value in (("n.brand", brand), ("n.reason_code", reason), ("c.lang", lang)):
        if value:
            sql += f" and {column}=%s"
            args.append(value)
    if q:
        sql += " and (c.awb ilike %s or n.customer_name ilike %s)"
        args += [f"%{q}%"] * 2
    return db.all_(sql + " order by (c.attention is not null) desc, c.updated_at desc limit %s", *args, min(limit, 300))


@router.get("/conversations/{cid}")
def detail(cid: UUID):
    c = get(cid)
    n = ingest.load_ndr(c["tenant_id"], c["ndr_id"])
    n["phone"] = "******" + (n["phone"] or "")[-4:]
    return {"conversation": {k: v for k, v in c.items() if k not in ("tenant_id", "busy_until")}, "ndr": {k: v for k, v in n.items() if k != "tenant_id"},
            "messages": db.all_("select id, sender, text, at from messages where conversation_id=%s order by id", cid),
            "timeline": db.all_("select id, actor, kind, detail, at from events where tenant_id=%s and awb=%s order by id", c["tenant_id"], c["awb"]),
            "writes": db.all_("select action, payload, status, tries, last_error, idem_key, created_at, done_at from writes where conversation_id=%s order by id", cid),
            "ai": db.all_("select model, tokens_in, tokens_out, ms, ok, sent, at from llm_calls where conversation_id=%s order by id", cid)}


@router.get("/conversations/{cid}/tms")
def live_tms(cid: UUID):
    """What the TMS itself shows right now, to compare with our timeline."""
    c = get(cid)
    key = db.one("select api_key from tenants where id=%s", c["tenant_id"])["api_key"]
    return TmsClient(key, deadline_s=15).shipment(c["awb"])


def get(cid):
    c = db.one("select * from conversations where id=%s", cid)
    if c is None:
        raise HTTPException(404)
    return c


def leased(cid):
    c = agent.lease(cid)
    if c is None:
        raise HTTPException(409, "The customer's message is being handled right now. Try again in a moment.")
    return agent.load_turn(c)


class Person(BaseModel):
    name: str = Field(default="Desk", max_length=40)


@router.post("/conversations/{cid}/takeover")
def takeover(cid: UUID, b: Person):
    t = leased(cid)
    if t.c["stage"] == "opted_out":
        agent.save(t)
        raise HTTPException(409, "This customer said STOP. Nobody may message them.")
    t.set(stage="human", human_by=b.name)
    t.event("human_took_over", b.name, "human")
    agent.save(t)
    return {"ok": True}


@router.post("/conversations/{cid}/handback")
def handback(cid: UUID):
    t = leased(cid)
    booked = t.booked() or t.c["outcome"] == "rto"
    t.set(stage="resolved" if booked else "open", human_by=None, attention=None, asked=None if booked else "start", plan={})
    t.event("handed_back_to_agent", "", "human")
    agent.save(t)
    return {"ok": True}


@router.post("/conversations/{cid}/resolve")
def mark_seen(cid: UUID):
    t = leased(cid)
    t.set(attention=None)
    t.event("desk_checked", "", "human")
    agent.save(t)
    return {"ok": True}


class HumanText(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


@router.post("/conversations/{cid}/say")
def human_say(cid: UUID, b: HumanText):
    c = get(cid)
    if c["stage"] == "opted_out":
        raise HTTPException(409, "This customer said STOP. Nobody may message them.")
    if c["stage"] != "human" or not c["human_by"]:
        raise HTTPException(409, "Take over the chat first")
    if agent.is_opted_out(c["tenant_id"], agent.load_turn(c).ndr, c["source"]):
        raise HTTPException(409, "This customer said STOP on another order. Nobody may message them.")
    db.run("insert into messages (conversation_id, sender, text) values (%s,'human',%s)", cid, b.text)
    db.run("update conversations set updated_at=now(), attention=null where id=%s", cid)
    return {"ok": True}


class DeskAction(BaseModel):
    action: str
    date: str | None = None
    slot: str | None = None
    replace: bool = False                                   # the person confirms they know a visit is already booked


@router.post("/conversations/{cid}/act")
def desk_act(cid: UUID, b: DeskAction):
    """A person books or returns the order. Same safe path as the agent, same rules."""
    t = leased(cid)
    try:
        if t.c["stage"] == "opted_out":
            raise HTTPException(409, "This customer said STOP, and the TMS refuses changes after that.")
        if b.action == "reattempt":
            why = dates.problem(date.fromisoformat(b.date or ""), b.slot, dates.now_ist())
            if why or b.slot not in config.SLOTS:
                raise HTTPException(422, {"sunday": "No delivery on Sundays", "too_far": "Only up to 3 days ahead", "past": "That day has passed",
                                          "slot_over": "That slot is over for today"}.get(why, "Choose a slot"))
            if t.booked() and not b.replace:
                raise HTTPException(409, "A visit is already booked. Couriers are penalised for double bookings. Tick 'replace' to change it.")
            t.set(plan={"day": b.date, "slot": b.slot, "note": "Booked by the NDR desk", "replace": b.replace}, rescued_at=None, visit=None if b.replace else t.c["visit"])
        elif b.action == "rto":
            t.set(plan={"rto": True})
        else:
            raise HTTPException(422, "Unknown action")
        who = t.c["human_by"]
        t.event("desk_decision", f"{b.action} {b.date or ''} {b.slot or ''}".strip(), "human")
        agent.commit(t)
        t.set(attention=None)
        if who and t.c["stage"] != "resolved":
            t.set(stage="human")
    except ValueError:
        raise HTTPException(422, "Choose a date") from None
    finally:
        agent.save(t)
    return {"ok": True, "pending": db.one("select count(*) n from writes where conversation_id=%s and status='pending'", cid)["n"]}


@router.post("/conversations/{cid}/remind")
def remind_now(cid: UUID):
    """For demos: do now what the clock would do later."""
    t = leased(cid)
    if t.c["stage"] not in agent.LIVE_STAGES:
        agent.save(t)
        raise HTTPException(409, "This chat is not waiting for the customer")
    jobs.remind(t)
    return {"ok": True}


@router.post("/conversations/{cid}/call")
def start_call(cid: UUID):
    t = leased(cid)
    stopped = t.c["stage"] == "opted_out" or agent.is_opted_out(t.c["tenant_id"], t.ndr, t.c["source"])
    if stopped or t.booked() or t.c["outcome"] == "rto":
        agent.save(t)
        raise HTTPException(409, "This customer said STOP. Nobody may call them." if stopped else "This order is already settled")
    if t.c["source"] == "live" and not jobs.awake(t.now):  # pretend customers can be called at any hour
        agent.save(t)
        raise HTTPException(409, "No calls between 9 PM and 8 AM")
    voice.ring(t)
    return {"url": f"/call/{t.c['token']}"}


class NewNdr(BaseModel):
    reason_code: str = "CUSTOMER_NOT_REACHABLE"
    language: str = "en"
    customer_name: str = Field(default="Asha Rao", max_length=40)


@router.post("/demo/ndr")
def demo_ndr(b: NewNdr):
    """Create a fresh failed delivery in the sandbox and contact the customer at once."""
    tenant = ingest.main_tenant()
    key = db.one("select api_key from tenants where id=%s", tenant)["api_key"]
    client = TmsClient(key)
    for attempt in range(5):
        data, wait, err = client._send_once("POST", "/v1/sandbox/ndr", b.model_dump(), {}, client.clock() + 30)
        if err is None:
            break
        client.sleep(wait or 0.5 * 2 ** attempt)
    else:
        raise TmsUnavailable("could not create a test shipment")
    ingest.save_ndr(tenant, data)
    conv, _ = agent.start(tenant, ingest.load_ndr(tenant, data["ndr_id"]), "simulated", client)
    return {"id": str(conv["id"]), "token": conv["token"], "awb": conv["awb"]}


@router.get("/brands")
def brands():
    names = db.all_("select distinct brand from ndrs order by 1")
    saved = {b["brand"]: b for b in db.all_("select * from brands")}
    base = {"tone": "friendly", "allowed_actions": ["reattempt", "address", "prepaid", "rto"], "languages": list(LANGS), "reminder_minutes": config.DEFAULT_REMINDER_MINUTES}
    return [{"brand": n["brand"], **base, **saved.get(n["brand"], {})} for n in names]


class Brand(BaseModel):
    tone: str = Field(pattern="^(friendly|formal)$")
    allowed_actions: list[str]
    languages: list[str]
    reminder_minutes: int = Field(ge=15, le=1440)


@router.put("/brands/{brand}")
def save_brand(brand: str, b: Brand):
    actions = [a for a in ("reattempt", "address", "prepaid", "rto") if a in b.allowed_actions]
    langs = [x for x in LANGS if x in b.languages] or ["en"]
    db.run("""insert into brands (brand, tone, allowed_actions, languages, reminder_minutes) values (%s,%s,%s,%s,%s)
              on conflict (brand) do update set tone=excluded.tone, allowed_actions=excluded.allowed_actions, languages=excluded.languages,
              reminder_minutes=excluded.reminder_minutes""", brand, b.tone, Jsonb(actions), Jsonb(langs), b.reminder_minutes)
    return {"ok": True}
