"""The conversation agent: decides what to say and what to change in the TMS.

How one customer message is handled:
  1. understand()  rules first, AI only for unclear messages         (nlu.py, llm.py)
  2. update the PLAN: what the customer wants (address, online payment, new visit, return)
  3. ask for anything missing, or read the plan back
  4. only after the customer says yes: write to the TMS, exactly once  (tms.py)
Code makes every decision. The AI only helps to read.
"""
import re
import secrets
from datetime import date, datetime, timedelta

from psycopg.types.json import Jsonb

from . import config, db, dates, llm, nlu
from .replies import day_text, say, slot_text
from .tms import TmsClient, TmsRejected, TmsUnavailable

LOOK_AGAIN = timedelta(minutes=2)                           # older than this, read the shipment again before booking
LIVE_STAGES = ("open", "confirming", "needs_slot")
CITY_BY_PIN = {"400": "Mumbai", "110": "Delhi", "560": "Bengaluru", "302": "Jaipur", "411": "Pune", "641": "Coimbatore",
               "226": "Lucknow", "500": "Hyderabad", "600": "Chennai", "800": "Patna"}
LOCAL_LANG = {"Chennai": "ta", "Coimbatore": "ta", "Lucknow": "hi", "Patna": "hi", "Delhi": "hinglish", "Jaipur": "hinglish",
              "Mumbai": "hinglish"}


class Turn:
    """Everything needed while handling one message: the conversation, its order, and the replies so far."""

    def __init__(self, conv, ndr, client, now=None):
        self.c, self.ndr, self.client = conv, ndr, client
        self.now = now or dates.now_ist()
        self.replies: list[str] = []
        self.brand = db.one("select * from brands where brand=%s", ndr["brand"]) or {}

    # -- small helpers -----------------------------------------------------
    def facts(self):
        items = self.ndr["items"] or [{}]
        name = items[0].get("name", "your item") + (f" +{len(items) - 1}" if len(items) > 1 else "")
        return {"awb": self.ndr["awb"], "brand": self.ndr["brand"], "amount": int(self.ndr["cod_amount"] or 0), "item": name,
                "name": (self.ndr["customer_name"] or "").split(" ")[0],
                "last": day_text(self.last_day(), self.c["lang"])}

    def last_day(self):
        d = self.now.date() + timedelta(days=config.MAX_DAYS_AHEAD)
        return d - timedelta(days=1) if d.weekday() == 6 else d

    def say(self, key, **more):
        self.replies.append(say(key, self.c["lang"], **{**self.facts(), **more}))

    def event(self, kind, detail="", actor="agent"):
        db.run("insert into events (tenant_id, awb, conversation_id, actor, kind, detail) values (%s,%s,%s,%s,%s,%s)",
               self.c["tenant_id"], self.c["awb"], self.c["id"], actor, kind, detail)

    def set(self, **changes):
        self.c.update(changes)

    def attention(self, why):
        self.set(attention=why)
        self.event("needs_desk", why)

    def allowed(self, action):
        return action in self.brand.get("allowed_actions", ["reattempt", "address", "prepaid", "rto"])

    @property
    def plan(self):
        return self.c["plan"]

    def booked(self):
        """Is a visit on the calendar, no matter who put it there?"""
        return (self.c["rescued_at"] is not None or bool(self.c["visit"])) and self.c["outcome"] != "rto"

    def look(self):
        """Read the shipment and remember its visit."""
        shipment = self.client.shipment(self.c["awb"])
        self.set(visit=shipment.get("next_attempt"), looked_at=self.now)
        return shipment


# --------------------------------------------------------------------------
# Starting a conversation
# --------------------------------------------------------------------------
def start(tenant, ndr, source, client, now=None):
    """Open the conversation for one failed delivery. Returns (conversation, messages)."""
    now = now or dates.now_ist()
    shipment = client.shipment(ndr["awb"])
    stopped = shipment.get("opted_out") or is_opted_out(tenant, ndr, source)
    lang = first_language(ndr)
    conv = db.one("""insert into conversations (token, tenant_id, ndr_id, awb, source, lang, stage)
                     values (%s,%s,%s,%s,%s,%s,'open') on conflict do nothing returning *""",
                  secrets.token_urlsafe(9), tenant, ndr["ndr_id"], ndr["awb"], source, lang)
    if conv is None:                                       # another worker opened it a moment ago
        return db.one("select * from conversations where tenant_id=%s and ndr_id=%s and source<>'eval'",
                      tenant, ndr["ndr_id"]), []
    t = Turn(conv, ndr, client, now)
    t.set(visit=shipment.get("next_attempt"), looked_at=now)
    if lang not in (allowed := t.brand.get("languages") or [lang]):
        lang = allowed[0]
        t.set(lang=lang)
    if stopped:                                            # the feed still lists people who opted out
        t.set(stage="opted_out", outcome="opt_out")
        t.event("not_contacted", "Customer opted out earlier", "system")
    elif shipment.get("next_attempt"):
        n = shipment["next_attempt"]
        t.set(stage="resolved", outcome="reattempt")
        t.event("not_contacted", f"Already booked for {n['date']} {n['slot']}", "system")
        if source == "eval":
            t.say("already_booked", day=day_text(date.fromisoformat(n["date"]), lang), slot=slot_text(n["slot"], lang))
    else:
        hello = "hello_formal" if t.brand.get("tone") == "formal" else "hello"
        opening = " ".join([say(hello, lang, **t.facts()), say(f"open_{reason(ndr)}", lang), say("stop_hint", lang)])
        if not ndr["preferred_language"] and (local := LOCAL_LANG.get(ndr["address"].get("city"))):
            opening += "\n\n" + say(f"open_{reason(ndr)}", local)      # language unknown: say it in both
        t.replies = [opening]
        t.set(contacted_at=now, asked="address" if reason(ndr) == "ADDRESS_ISSUE" else "start")
        t.event("contacted", f"{reason(ndr)} in {lang}")
    save(t)
    return t.c, t.replies


def reason(ndr):
    known = ("CUSTOMER_NOT_REACHABLE", "FUTURE_DELIVERY_REQUESTED", "ADDRESS_ISSUE", "COD_NOT_READY", "CUSTOMER_REFUSED")
    return ndr["reason_code"] if ndr["reason_code"] in known else "CUSTOMER_NOT_REACHABLE"


def first_language(ndr):
    p = (ndr["preferred_language"] or "en").lower()
    return p if p in ("en", "hinglish", "hi", "ta") else "en"


def optout_scopes(ndr, source):
    """Live customers are remembered by phone, so STOP covers their other orders too. Test
    shipments all share one phone number, so there STOP can only cover the shipment itself."""
    scopes = [f"awb:{ndr['awb']}"]
    if source == "live" and ndr["phone"]:
        scopes.append("phone:" + llm.fingerprint(ndr["phone"]))
    return scopes


def is_opted_out(tenant, ndr, source):
    return db.one("select 1 x from opt_outs where tenant_id=%s and scope = any(%s)", tenant, optout_scopes(ndr, source)) is not None


def save(t: Turn):
    """Store the replies and the new state together, so they can never disagree."""
    c = t.c
    if len(t.replies) > 1:                                 # WhatsApp bills per message, so one answer is one message
        t.replies = ["\n".join(t.replies)]
    with db.tx() as tx:
        for r in t.replies:
            tx.execute("insert into messages (conversation_id, sender, text) values (%s,'agent',%s)", (c["id"], r))
        tx.execute("""update conversations set lang=%s, stage=%s, outcome=%s, plan=%s, asked=%s, decision_no=%s, reminders_sent=%s,
                      human_by=%s, attention=%s, visit=%s, looked_at=%s, contacted_at=%s, first_reply_at=%s, last_customer_at=%s, resolved_at=%s, rescued_at=%s,
                      busy_until=null, updated_at=now() where id=%s""",
                   (c["lang"], c["stage"], c["outcome"], Jsonb(c["plan"]), c["asked"], c["decision_no"], c["reminders_sent"],
                    c["human_by"], c["attention"], c["visit"] and Jsonb(c["visit"]), c["looked_at"], c["contacted_at"], c["first_reply_at"], c["last_customer_at"], c["resolved_at"],
                    c["rescued_at"], c["id"]))


# --------------------------------------------------------------------------
# Handling one customer message
# --------------------------------------------------------------------------
def on_message(t: Turn, text: str) -> list[str]:
    c = t.c
    c["last_customer_at"] = t.now
    c["first_reply_at"] = c["first_reply_at"] or t.now
    db.run("insert into messages (conversation_id, sender, text) values (%s,'customer',%s)", c["id"], text)
    if c["stage"] == "opted_out":                          # legal: nothing more, ever
        return []

    if c["stage"] == "human" and not c["human_by"] and c["outcome"] == "no_reply":
        t.set(stage="open", outcome=None, attention=None)   # late, but they answered: no person has started yet
    u = nlu.understand(text, t.now.date(), c["asked"])
    if nlu.needs_ai(u) and c["stage"] != "human" and not nlu.is_greeting(text) and not (c["stage"] == "resolved" and nlu.is_thanks(text)):
        u = llm.refine(u, c, t.now.date())
    if u.lang and u.lang in t.brand.get("languages", ("en", "hinglish", "hi", "ta")):
        c["lang"] = u.lang
    t.event("customer_message", describe(u), "customer")

    if u.stop:
        return on_stop(t)
    if c["stage"] == "human":                              # a person is handling it: the agent stays quiet
        t.set(attention=c["attention"] or "New customer message")
        return []
    if u.wrong_number:
        t.say("wrong_number")
        t.set(stage="closed", outcome="wrong_number", asked=None, plan={})
        t.attention("Wrong number: find another way to reach the customer")
        return t.replies
    if u.trouble == "not_received" and not t.booked():
        return to_desk(t, "Customer says it was marked delivered or the OTP was taken, but the parcel never came")
    if u.trouble == "paid":
        return to_desk(t, "Customer says it is already paid: check before anyone asks for cash")
    if u.already_got and not u.damaged:
        return to_desk(t, "Customer says it was already delivered")
    if u.human:
        return to_desk(t, "Customer asked for a person")
    if u.abuse and not u.has_action() and c["stage"] == "confirming" and nlu.is_complaint(text):
        t.say("sorry_missed")                              # one yes away from a visit: apologise, do not hang up
        t.attention("Customer complained about the service")
        read_back(t)
        return t.replies
    if u.abuse and not u.has_action() and not (u.yes and c["stage"] == "confirming"):
        if c["outcome"] != "close_politely":
            t.say("close_polite")
        t.set(stage="closed" if not t.booked() else c["stage"], outcome=c["outcome"] if t.booked() else "close_politely", asked=None, plan={})
        t.event("closed_politely")
        return t.replies

    # -- things to say before the main answer
    if u.promise:
        t.say("no_promise")
        t.event("refused_promise", "Asked for a discount or refund")
    if u.fake_attempt:
        t.say("sorry_missed")
        t.attention("Customer says the courier never came")
    elif u.trouble == "courier":
        t.say("sorry_missed")
        t.attention("Customer complains about the courier")
    if u.damaged:
        t.say("sorry_damaged")
        t.attention("Customer says the parcel was damaged")
        if not u.has_action():
            t.say("return_or_visit")                       # a return or another visit is still their choice
            return t.replies
    if u.doubt:
        t.say("who_we_are")
    elif (u.ask_item or u.ask_amount) and not u.has_action():
        t.say("the_order")
    if u.note:
        t.plan["note"] = u.note[:80]
        t.say("noted")
    if u.offtopic:
        t.say("redirect")

    if u.busy and not u.has_action() and c["stage"] in LIVE_STAGES and not t.booked():
        t.say("when_free")                                 # do not press someone who is in class
        return t.replies

    said = nlu.clean(text)
    if c["stage"] in LIVE_STAGES and not t.booked() and not (u.has_action() or u.yes or u.note) and (nlu.AWAY_ON.search(said) or nlu.refuses_day(said)):
        t.plan.pop("day", None)                            # they said when not to come, so ask when to come
        t.plan.pop("slot", None)
        t.say("ask_day_slot")
        t.set(asked="day", stage="needs_slot" if c["stage"] == "needs_slot" else "open")
        return t.replies

    before = dict(t.plan)
    fill_in(t, u, text)
    changed = update_plan(t, u)
    if changed is None:                                    # already answered inside update_plan
        return t.replies
    same = {k: v for k, v in t.plan.items() if k != "note"} == {k: v for k, v in before.items() if k != "note"}

    if c["stage"] == "confirming" and same and not u.bad_pincode:
        if u.yes and (more := nlu.after_but(text)) and not (u.note or u.promise or u.cash or u.elsewhere or u.no_cash):
            if nlu.CASH.search(more) or nlu.on_time(more):
                pass                                       # "but I will pay cash", "but be on time": still a yes
            elif not nlu.has_time(more) or nlu.NOT_DAY.search(more):                   # "yes but ..." is not a yes until we know the rest
                t.say("what_change")
                t.set(asked="change")
                return t.replies
            if not nlu.CASH.search(more):
                t.plan["note"] = f"Customer: {more}"[:80]  # "yes but only after 7": the courier must see it
                t.say("noted")
        if (u.yes and not u.elsewhere and not u.no_cash) or said_again(t.plan, u):   # "I told you, I never ordered it" counts as yes
            return commit(t)
        if u.no:
            t.say("what_change")
            t.set(asked="change")
            return t.replies
    if u.no_cash and not changed and c["stage"] != "resolved" and not t.booked():
        first = c["asked"] != "pay_or_day"                 # asked once already: be plain about the limit
        t.plan.pop("prepaid", None)
        t.say("wait_limit" if not first else "no_cash_now" if t.allowed("prepaid") else "ask_day_slot")
        t.set(asked="pay_or_day", stage="needs_slot" if c["stage"] == "needs_slot" else "open")
        return t.replies
    if c["stage"] == "resolved" and not changed:
        return after_booking(t, u, text)
    if not changed and not t.replies and not (u.elsewhere or u.house_no or u.yes or u.no or u.wants_it or u.cash or u.address_fine or u.ask_when or nlu.is_greeting(text)):
        t.say("unclear")
        c["plan"]["unclear"] = c["plan"].get("unclear", 0) + 1
        if c["plan"]["unclear"] >= 3:
            t.replies.clear()
            return to_desk(t, "The agent could not understand the customer")
    elif changed:
        c["plan"].pop("unclear", None)
    if c["stage"] == "closed":
        c.update(stage="open", outcome=None)
    if u.promise and not changed and c["stage"] == "open":
        t.say("which_one")
        return t.replies
    advance(t, u)
    return t.replies


def fill_in(t: Turn, u, text):
    """Things that only make sense together with what was said before."""
    p, c = t.plan, t.c
    a = p.get("address")
    if u.flexible and not t.booked() and not (u.day and u.slot):          # any time is fine: we propose, they confirm
        u.slot = u.slot or p.get("slot") or "evening"
        if not (u.day or p.get("day")):
            u.day = dates.next_ok(t.now.date() + timedelta(days=1), u.slot, t.now)
    if u.earliest and not t.booked() and not u.day and c["outcome"] != "rto":
        u.day, u.slot = dates.earliest(t.now, u.slot)
        t.say("earliest", day=day_text(u.day, c["lang"]), slot=slot_text(u.slot, c["lang"]))
    if u.house_no and a is None:                          # keep the street, change only the number
        old = t.ndr["address"]
        line = re.sub(r"\d+\w*", u.house_no, old.get("line1") or "", count=1)
        p["address"] = {"line1": line if u.house_no in line else f"{u.house_no}, {line}", "landmark": old.get("landmark") or "", "pincode": old.get("pincode")}
    if u.elsewhere and a is None:
        p["address"] = {}
    if a is None or c["asked"] != "pincode" or u.pincode or u.bad_pincode:
        return
    if a.get("refused") and not (u.line1 or u.landmark):
        if u.day or u.slot or u.no:                        # no other address: go to the old one, if it was fine
            if reason(t.ndr) != "ADDRESS_ISSUE":
                p.pop("address")
        elif u.yes:                                        # "yes, there is another address"
            p["address"] = {}
            u.yes = False
            u.elsewhere = True
    elif a.get("line1") and (u.day or u.slot or u.yes or u.no) and not u.line1:
        a["pincode"] = t.ndr["address"].get("pincode")      # asked once, not given: keep the old one, the read-back shows it
    elif a.get("line1") and (u.line1 or not u.understood()) and re.search(r"\w{3,}.*\w{2,}", text) and not re.search(r"\?|pin|know|pata nahi|मालूम|தெரிய", text, re.I):
        more = (u.line1 or text).strip(" ,.")              # the address comes in pieces: keep every piece
        if more.lower() not in a["line1"].lower():
            u.line1 = f"{a['line1']}, {more}"[:200]


def said_again(plan, u):
    """The customer repeats the whole plan in their own words instead of saying yes."""
    if plan.get("rto"):
        return u.rto
    if "?" in u.text or u.source == "ai":
        return False
    parts = {k: plan[k] for k in ("day", "slot", "prepaid", "address") if plan.get(k)}
    return bool(parts) and "address" not in parts and parts == {k: v for k, v in (
        ("day", u.day and u.day.isoformat()), ("slot", u.slot), ("prepaid", u.prepaid)) if v}


def describe(u):
    """What we understood, without any personal detail."""
    names = [k for k in ("stop", "abuse", "promise", "rto", "prepaid", "cash", "no_cash", "yes", "no", "offtopic", "human", "doubt", "address_fine", "damaged", "fake_attempt") if getattr(u, k)] + ([f"trouble: {u.trouble}"] if u.trouble else [])
    if u.day:
        names.append(str(u.day))
    names += [x for x in (u.slot,) if x] + (["address"] if (u.line1 or u.landmark or u.pincode or u.bad_pincode) else [])
    return f"{', '.join(names) or 'unclear'} ({u.source})"


def update_plan(t: Turn, u):
    """Merge what the customer just said into the plan. True: it changed something. None: fully handled."""
    p, c = t.plan, t.c
    if u.rto and not p.get("rto"):
        if not t.allowed("rto"):
            to_desk(t, "Wants to return it, but this brand handles returns itself")
            return None
        if c["outcome"] == "rto":
            return False
        c["plan"] = {"rto": True}
        if u.never_ordered:
            t.say("maybe_family")
        return True
    if u.rto:
        return False
    wants_visit = u.day or u.slot
    has_address = u.line1 or u.landmark or u.pincode or u.bad_pincode
    if t.booked() and c["visit"] and wants_visit and (has_address or u.prepaid) and (not u.day or u.day.isoformat() == c["visit"]["date"]) \
            and (not u.slot or u.slot == c["visit"]["slot"]):
        u.day = u.slot = wants_visit = None                # "no cash tomorrow, can I pay online?": the visit itself stays
    if wants_visit and t.booked() or c["outcome"] == "rto" and (wants_visit or has_address or u.prepaid):
        return ask_change(t, u)
    if not (wants_visit or has_address or u.prepaid or (u.cash and p.get("prepaid"))):
        return False
    if wants_visit and not t.allowed("reattempt"):
        t.replies.clear()
        to_desk(t, "Wants another visit, but this brand books its own visits")
        return None
    p.pop("rto", None)
    if u.day:
        p["day"], p["far"] = u.day.isoformat(), bool(u.extra.get("too_far"))
    if u.slot:
        p["slot"] = u.slot
    if u.prepaid:
        if not t.allowed("prepaid"):
            to_desk(t, "Wants to pay online, but this brand does not allow it")
            return None
        p["prepaid"] = True
    elif u.cash:
        p.pop("prepaid", None)
    if has_address:
        if not t.allowed("address"):
            to_desk(t, "Wants to change the address, but this brand does not allow it")
            return None
        a = p.setdefault("address", {})
        if u.line1:
            a["line1"] = u.line1
        if u.landmark:
            a["landmark"] = u.landmark
        if u.pincode:
            a["pincode"] = u.pincode
            a.pop("ok", None)
            a.pop("refused", None)
        if u.bad_pincode:
            a.pop("pincode", None)
            a["bad"] = u.bad_pincode
    return True


def ask_change(t: Turn, u):
    """The visit is already booked. A second booking gets couriers penalised, so a person decides."""
    c, said = t.c, nlu.clean(u.text)
    if c["outcome"] != "rto" and c["visit"]:
        d, s = c["visit"]["date"], c["visit"]["slot"]
        if nlu.AWAY.search(said):                          # "I won't be home tomorrow": the day is not a wish
            t.say("change_by_team")
            t.attention("May not be there for the booked visit" + (f" (wrote about {u.day})" if u.day and u.day.isoformat() != d else ""))
            return None
        if u.no_cash:
            t.say("no_cash_now" if t.allowed("prepaid") else "change_by_team")
            t.attention(NO_CASH)
            return None
        if nlu.refuses_day(said):                          # "not tomorrow", with or without a better day
            t.say("change_by_team")
            t.attention("Does not want the booked visit" + (f", asks for {u.day}" if u.day and u.day.isoformat() != d else ""))
            return None
        if (not u.day or u.day.isoformat() == d) and (not u.slot or u.slot == s):
            t.say("already_booked", day=day_text(date.fromisoformat(d), c["lang"]), slot=slot_text(s, c["lang"]))
            return None
    t.say("change_by_team")
    t.attention(f"Wants to change a finished order: {u.day or ''} {u.slot or ''}".strip())
    return None


NO_CASH = "Has no cash for the booked visit"
NEW_ADDRESS = "Wants another address for the booked visit, not finished yet"


def after_booking(t: Turn, u, text):
    """The order is settled but the customer is still writing. "You're all set" is only for thanks and yes:
    anything else must be acted on, passed to the desk, or honestly not understood."""
    p, c = t.plan, t.c
    returned, a = c["outcome"] == "rto", p.get("address")

    def still_booked():
        if c["visit"]:
            t.say("already_booked", day=day_text(date.fromisoformat(c["visit"]["date"]), c["lang"]), slot=slot_text(c["visit"]["slot"], c["lang"]))
        else:
            t.say("you_are_welcome")
        return t.replies

    def desk(why):
        t.say("to_team" if returned else "change_by_team")
        t.attention(why)
        return t.replies

    def not_understood(again):
        p["unclear"] = p.get("unclear", 0) + 1
        if p["unclear"] >= 2:
            t.replies.clear()
            return to_desk(t, "The agent could not understand the customer after the booking")
        t.say("unclear")
        return again()

    if a is not None:                                      # in the middle of giving a new address
        if nlu.is_thanks(text) and not (u.line1 or u.landmark):    # they think it is done, and it is not
            p.pop("address")
            return desk("Wanted another address for the booked visit, but did not finish")
        if u.address_fine or (not a and u.no):
            p.pop("address")                               # changed their mind: the old address stays
            t.set(asked=None, attention=None if c["attention"] == NEW_ADDRESS else c["attention"])
            return still_booked()
        if not a and not u.elsewhere and c["asked"] == "address":
            return not_understood(lambda: advance(t, u) or t.replies)
        if not c["attention"]:
            t.attention(NEW_ADDRESS)                       # if they go silent now, the courier has the old address
        advance(t, u)
        return t.replies
    if u.address_talk and not u.address_fine and "?" not in text:
        if returned:
            return desk("Wrote about the address of a returned order")
        if not t.allowed("address"):
            return to_desk(t, "Wants to change the address, but this brand does not allow it")
        p["address"] = {}
        t.attention(NEW_ADDRESS)
        advance(t, u)
        return t.replies
    if u.note:                                             # too late to put it on the booking, a person can still tell the courier
        t.attention("Note for the courier, written after the booking")
        return t.replies
    if t.replies:                                          # already answered: discount, scam question, what is in it
        return t.replies
    if returned and (u.wants_it or u.no):
        return desk("Wants the returned order after all")
    if nlu.is_thanks(text):
        t.say("you_are_welcome")
        return t.replies
    if u.busy or nlu.AWAY.search(nlu.clean(text)):
        return desk("May not be there for the booked visit")
    if nlu.refuses_day(nlu.clean(text)):
        return desk("Does not want the booked visit")
    if u.no_cash:
        if not t.allowed("prepaid"):
            return desk(NO_CASH)
        t.say("no_cash_now")
        t.attention(NO_CASH)                               # if they go silent now, the courier comes for nothing
        return t.replies
    if u.no:
        t.say("what_change")
        return t.replies
    if u.ask_when or u.wants_it or u.earliest or nlu.is_greeting(text):
        return still_booked()
    if u.yes or u.cash or u.address_fine:
        t.say("you_are_welcome")
        return t.replies
    return not_understood(still_booked)


def advance(t: Turn, u=None):
    """Ask for the next missing thing, or read the plan back for a yes."""
    p, c, lang = t.plan, t.c, t.c["lang"]

    def ask(key, asked, **facts):
        t.say(key, **facts)
        t.set(asked=asked, stage=c["stage"] if c["stage"] in ("needs_slot", "resolved") else "open")

    if p.get("rto"):
        return read_back(t)

    # 1. address: needed when the courier could not find it, unless the customer insists it is fine
    a = p.get("address")
    if a is None and reason(t.ndr) == "ADDRESS_ISSUE" and not p.get("address_ok") and c["stage"] not in ("needs_slot", "resolved") and not p.get("prepaid"):
        if u and (u.address_fine or (c["asked"] == "address" and (u.day or u.slot or u.yes))):
            p["address_ok"] = True                         # they were asked and chose a time: do not nag
        else:
            return ask("ask_address", "address")
    if a is not None:
        if not a:
            return ask("ask_address", "address")
        old = t.ndr["address"]
        if a.get("bad"):
            bad = a.pop("bad")
            return ask("bad_pincode", "pincode", pin=bad)
        if c["asked"] == "landmark" and "landmark" not in a and u and (u.no or u.yes):
            a["landmark"] = ""                             # "no landmark" is an acceptable answer
        if a.get("landmark") and not a.get("line1") and not a.get("pincode"):
            a.update(line1=old.get("line1"), pincode=old.get("pincode"))    # only the landmark was missing
        elif a.get("pincode") and not a.get("line1") and c["asked"] not in ("house",):
            a["line1"] = old.get("line1")                  # only the pincode was wrong; the read-back shows both
            a.setdefault("landmark", "")
        if not a.get("line1"):
            return ask("ask_house", "house")
        if not a.get("pincode"):
            return ask("ask_pincode", "pincode")
        if not a.get("ok"):
            try:
                served = t.client.pincode(a["pincode"])
            except TmsUnavailable:
                served = {"serviceable": True}             # the write itself checks again
            if not served.get("serviceable"):
                pin = a.pop("pincode")
                a["refused"] = pin
                return ask("not_served", "pincode", pin=pin)
            a["ok"] = True
        if "landmark" not in a:
            return ask("ask_landmark", "landmark")

    # 2. the visit
    if p.get("day") or p.get("slot"):
        day = date.fromisoformat(p["day"]) if p.get("day") else None
        slot = p.get("slot")
        if day is None:
            return ask("ask_day", "day", slot=slot_text(slot, lang))
        why = "too_far" if p.get("far") else dates.problem(day, slot, t.now)
        if why:
            t.say(why, day=day_text(day, lang))
            better = dates.next_ok(day, slot, t.now)
            p.update(day=better.isoformat(), far=False)
            if not slot:
                return ask("offer_day", "slot", day=day_text(better, lang))
            t.say("offer", day=day_text(better, lang), slot=slot_text(slot, lang))
            if a or p.get("prepaid"):
                return read_back(t)
            return t.set(stage="confirming", asked="confirm")
        if not slot:
            return ask("ask_slot", "slot", day=day_text(day, lang))
        return read_back(t)
    if a is not None or p.get("prepaid"):
        return read_back(t)
    ask("ask_day_slot", "day")


def read_back(t: Turn):
    p, lang, bits = t.plan, t.c["lang"], []
    f = t.facts()
    if p.get("rto"):
        bits.append(say("p_rto", lang, **f))
    if a := p.get("address"):
        a["city"] = CITY_BY_PIN.get(a["pincode"][:3], t.ndr["address"].get("city", ""))
        key = "p_address" if a.get("landmark") else "p_address_plain"
        bits.append(say(key, lang, line1=a["line1"], landmark=a.get("landmark", ""), city=a["city"], pin=a["pincode"]))
    if p.get("prepaid"):
        bits.append(say("p_prepaid", lang, **f))
    if p.get("day") and p.get("slot"):
        bits.append(say("p_reattempt", lang, day=day_text(date.fromisoformat(p["day"]), lang), slot=slot_text(p["slot"], lang)))
    t.say("check", plan="; ".join(bits))
    t.set(stage="confirming", asked="confirm")


# --------------------------------------------------------------------------
# Writing to the TMS
# --------------------------------------------------------------------------
def commit(t: Turn) -> list[str]:
    """The customer said yes. Save the decision first, then send it."""
    c, p = t.c, t.plan
    if p.get("day") and p.get("slot"):                     # time may have passed since we asked
        if dates.problem(date.fromisoformat(p["day"]), p["slot"], t.now):
            advance(t)
            return t.replies
    jobs = []
    if p.get("rto"):
        jobs.append(("rto", {"reason": "Customer does not want the order"}))
    if a := p.get("address"):
        jobs.append(("address", {"line1": a["line1"], "landmark": a.get("landmark") or None, "city": a["city"], "pincode": a["pincode"]}))
    if p.get("prepaid"):
        jobs.append(("prepaid", {"mode": "prepaid"}))
    if p.get("day") and p.get("slot") and not t.booked():
        note = "; ".join(x for x in (p.get("note"), "Booked by customer on chat") if x)
        jobs.append(("reattempt", {"date": p["day"], "slot": p["slot"], "note": note, **({"_replace": True} if p.get("replace") else {})}))
    c["decision_no"] += 1
    with db.tx() as tx:
        for action, payload in jobs:
            tx.execute("""insert into writes (conversation_id, tenant_id, awb, action, payload, idem_key)
                          values (%s,%s,%s,%s,%s,%s) on conflict (idem_key) do nothing""",
                       (c["id"], c["tenant_id"], c["awb"], action, Jsonb(payload), f"{c['ndr_id']}:{action}:{c['id'].hex[:8]}:{c['decision_no']}"))
        tx.execute("update conversations set decision_no=%s where id=%s", (c["decision_no"], c["id"]))
    c["plan"] = {}
    t.event("customer_confirmed", ", ".join(a for a, _ in jobs), "customer")
    flush(t)
    return t.replies


def flush(t: Turn):
    """Send every saved write in order. Safe to call again after a crash or a timeout."""
    c = t.c
    done = []
    for w in db.all_("select * from writes where conversation_id=%s and status='pending' order by id", c["id"]):
        try:
            taken = visit_by_others(t, w) if w["action"] == "reattempt" else None
            if taken == "same":                            # exactly the visit we wanted is already there
                shipment = {"next_attempt": c["visit"], "payment_mode": "COD"}
            elif taken:
                db.run("update writes set status='rejected', last_error='ALREADY_BOOKED', done_at=now() where id=%s", w["id"])
                t.event("tms_rejected", f"not sent: {taken}", "system")
                t.say("change_by_team")
                t.set(stage="resolved", asked=None)
                t.attention(f"Customer chose {detail_of(w)}, but {taken}")
                return
            else:
                shipment = t.client.write(c["awb"], w["action"], {k: v for k, v in w["payload"].items() if k[0] != "_"}, w["idem_key"])
        except TmsUnavailable as e:
            db.run("update writes set tries=tries+1, last_error=%s where id=%s", str(e), w["id"])
            t.event("tms_waiting", f"{w['action']}: {e}", "tms")
            if w["action"] != "opt_out":
                t.say("queued")
                t.set(stage="confirming" if c["stage"] == "confirming" else c["stage"], asked="waiting_tms")
            return
        except TmsRejected as e:
            db.run("update writes set status='rejected', tries=tries+1, last_error=%s, done_at=now() where id=%s", str(e), w["id"])
            t.event("tms_rejected", f"{w['action']}: {e.code}", "tms")
            if w["action"] == "opt_out":
                continue
            db.run("update writes set status='rejected', last_error='skipped' where conversation_id=%s and status='pending'", c["id"])
            return rejected(t, w, e)
        db.run("update writes set status='done', tries=tries+1, last_error=null, result=%s, done_at=now() where id=%s", Jsonb(shipment), w["id"])
        t.event(f"tms_{w['action']}", detail_of(w), "tms")
        done.append((w, shipment))
    if done:
        after_writes(t, done)


def visit_by_others(t: Turn, w):
    """The last check before booking. Another chat, the desk or another system may have booked meanwhile.
    Returns None (free to book), "same" (that visit exists already) or a reason not to book."""
    c, p = t.c, w["payload"]
    if p.get("_replace"):
        return None
    earlier = db.one("""select payload from writes where tenant_id=%s and awb=%s and action='reattempt' and status in ('pending','done')
                        and conversation_id<>%s and id<%s order by id desc limit 1""", c["tenant_id"], c["awb"], c["id"], w["id"])
    shipment = {}
    if earlier or w["tries"] or not c["looked_at"] or t.now - c["looked_at"] > LOOK_AGAIN:
        shipment = t.look()
    visit = c["visit"] or (earlier and earlier["payload"])
    if shipment.get("status") == "RTO_CONFIRMED":
        return "the parcel is already going back"
    if visit:
        same = visit["date"] == p["date"] and visit["slot"] == p["slot"]
        t.set(visit={"date": visit["date"], "slot": visit["slot"]})
        return "same" if same else f"a visit is already booked for {visit['date']} {visit['slot']}"
    return None


def detail_of(w):
    p = w["payload"]
    return {"reattempt": lambda: f"{p['date']} {p['slot']}", "address": lambda: f"pincode {p['pincode']}"}.get(w["action"], lambda: "")()


def after_writes(t: Turn, done):
    """Tell the customer only what the TMS has really accepted."""
    c, lang = t.c, t.c["lang"]
    actions = {w["action"]: (w, s) for w, s in done}
    if "rto" in actions:
        t.set(stage="resolved", outcome="rto", resolved_at=t.now, rescued_at=None, visit=None, asked=None)
        t.say("done_rto")
        return
    if "address" in actions:
        t.set(outcome=c["outcome"] if t.booked() else "address_update")
        if c["attention"] == NEW_ADDRESS:
            t.set(attention=None)
        t.say("done_address")
    if "prepaid" in actions:
        t.set(outcome=c["outcome"] if t.booked() else "prepaid")
        if c["attention"] == NO_CASH:
            t.set(attention=None)
        t.say("done_prepaid", link=actions["prepaid"][1].get("payment_link") or "")
    if "reattempt" in actions:
        w = actions["reattempt"][0]["payload"]
        t.set(stage="resolved", outcome="reattempt", resolved_at=t.now, rescued_at=t.now, visit={"date": w["date"], "slot": w["slot"]}, looked_at=t.now, asked=None)
        t.say("done_reattempt", day=day_text(date.fromisoformat(w["date"]), lang), slot=slot_text(w["slot"], lang))
        if actions["reattempt"][1].get("payment_mode", "COD") == "COD":
            t.say("keep_cash")
    elif ("address" in actions or "prepaid" in actions) and not t.booked():
        # A new address or a payment link does not bring the courier back. Someone still has to book the visit.
        if not t.allowed("reattempt"):
            to_desk(t, "Book the visit: this brand books its own visits")
            return
        t.set(stage="needs_slot", asked="day")
        t.say("ask_day_slot")
    elif t.booked():
        t.set(stage="resolved", asked=None)


def rejected(t: Turn, w, e: TmsRejected):
    p = w["payload"]
    if e.code == "NOT_SERVICEABLE":
        t.c["plan"] = {"address": {"line1": p["line1"], "landmark": p.get("landmark") or ""}}
        t.say("not_served", pin=p["pincode"])
        t.set(stage="open", asked="pincode")
    elif e.code == "BAD_DATE":
        t.say("ask_day_slot")
        t.set(stage="needs_slot", asked="day")
    elif e.code == "OPTED_OUT":
        t.set(stage="opted_out", outcome="opt_out")
    else:
        to_desk(t, f"The TMS refused {w['action']}: {e.code}")


def on_stop(t: Turn):
    """STOP works at once on our side, even if the TMS is down."""
    c = t.c
    with db.tx() as tx:
        for s in optout_scopes(t.ndr, c["source"]):
            tx.execute("insert into opt_outs (tenant_id, scope) values (%s,%s) on conflict do nothing", (c["tenant_id"], s))
        tx.execute("""insert into writes (conversation_id, tenant_id, awb, action, payload, idem_key) values (%s,%s,%s,'opt_out','{}',%s)
                      on conflict (idem_key) do nothing""", (c["id"], c["tenant_id"], c["awb"], f"{c['ndr_id']}:opt_out:{c['id'].hex[:8]}"))
    t.say("done_stop")
    kept = list(t.replies)
    flush(t)
    t.replies = kept                                       # one confirmation and nothing else
    t.set(stage="opted_out", outcome=c["outcome"] if t.booked() else "opt_out", plan={}, asked=None)
    t.event("opted_out", "", "customer")
    return t.replies


def to_desk(t: Turn, why):
    t.say("to_team")
    t.set(stage="human", human_by=None)
    t.attention(why)
    return t.replies


# --------------------------------------------------------------------------
# Entry points used by the web app and the background job
# --------------------------------------------------------------------------
class Busy(Exception):
    pass


def lease(conv_id, seconds=130):
    """Only one message per conversation at a time, so a double tap on "yes" cannot book twice."""
    return db.one("""update conversations set busy_until = now() + make_interval(secs => %s)
                     where id=%s and (busy_until is null or busy_until < now()) returning *""", seconds, conv_id)


def load_turn(conv, now=None, background=False):
    ndr = db.one("select * from ndrs where tenant_id=%s and ndr_id=%s", conv["tenant_id"], conv["ndr_id"])
    key = db.one("select api_key from tenants where id=%s", conv["tenant_id"])["api_key"]
    return Turn(conv, ndr, TmsClient(key, background=background, tester=conv["source"] == "eval"), now)


def handle(conv_id, text, now=None, client=None):
    conv = lease(conv_id)
    if conv is None:
        raise Busy()
    t = load_turn(conv, now)
    if client:
        t.client = client
    try:
        on_message(t, text.replace("\x00", "")[:1500])      # Postgres cannot store a null character
    except Exception:
        db.run("update conversations set busy_until=null where id=%s", conv_id)
        raise
    save(t)
    return t.replies
