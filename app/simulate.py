"""Pretend customers for the demo. They only exist while the app uses its own TMS sandbox account.

A share of the customers we contact "answer", with messages from the client's 300 samples. Their chats
are marked `simulated` everywhere, and the rest stay silent, so reminders and the desk queue can be seen too.
"""
import json
import random
import time
from pathlib import Path

from psycopg.types.json import Jsonb

from . import agent, config, db

SAMPLES = json.loads((Path(__file__).parent / "simulated.json").read_text(encoding="utf-8"))
LANGS = {None: ("en", "hinglish"), "en": ("en",), "hi": ("hi", "hinglish"), "ta": ("ta",), "hinglish": ("hinglish",)}
GO_ON = {"en": ("tomorrow evening", "evening", "yes"), "hinglish": ("kal shaam", "shaam", "haan"),
         "hi": ("कल शाम", "शाम", "हाँ"), "ta": ("நாளை மாலை", "மாலை", "ஆம்")}


def assign():
    """Decide for each newly contacted customer whether they will answer, and with what."""
    rows = db.all_("""select c.id, n.reason_code, n.preferred_language from conversations c join ndrs n on n.tenant_id=c.tenant_id and n.ndr_id=c.ndr_id
                      where c.source='live' and c.stage='open' and c.first_reply_at is null
                        and not exists (select 1 from simulations s where s.conversation_id=c.id) limit 40""")
    for r in rows:
        turns = []
        if random.random() < config.SIMULATED_SHARE:
            options = [t for lang in LANGS.get(r["preferred_language"], ("en",)) for t in SAMPLES.get(f"{r['reason_code']}|{lang}", [])]
            turns = random.choice(options) if options else []
        with db.tx() as tx:
            tx.execute("insert into simulations (conversation_id, turns, next_at) values (%s,%s,now() + make_interval(secs => %s)) on conflict do nothing",
                       (r["id"], Jsonb(turns), random.randint(60, 1500)))
            if turns:
                tx.execute("update conversations set source='simulated' where id=%s", (r["id"],))


def speak(stop_at, client, limit=5):
    """Send the next message of every pretend customer whose turn it is."""
    n = 0
    for r in db.all_("select * from simulations where jsonb_array_length(turns) > 0 and next_at < now() order by next_at limit %s", limit):
        if time.monotonic() > stop_at:
            break
        try:
            agent.handle(r["conversation_id"], r["turns"][0], client=client)
        except agent.Busy:
            continue
        left, c = r["turns"][1:], db.one("select stage, asked, lang from conversations where id=%s", r["conversation_id"])
        if c["stage"] in ("human", "closed", "opted_out", "resolved"):
            left = []
        elif not left and r["extra"] < 3:                  # the sample is over but the agent still needs something
            day, slot, yes = GO_ON[c["lang"]]
            left = {"day": [day], "start": [day], "pay_or_day": [day], "slot": [slot], "confirm": [yes]}.get(c["asked"], [])
        db.run("update simulations set turns=%s, extra=extra+1, next_at=now() + make_interval(secs => %s) where conversation_id=%s",
               Jsonb(left), random.randint(30, 200), r["conversation_id"])
        n += 1
    return n
