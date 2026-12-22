"""The voice call for customers who did not answer our messages.

The desk starts it. The customer's side is a web page that rings like a phone, speaks with the
browser's voice and listens with its speech recognition. What the customer says goes through the
same agent as chat, so the same rules, read-back and exactly-once booking apply.
"""
import re

from . import agent, db
from .replies import say

RUPEES = {"hi": "रुपये", "ta": "ரூபாய்"}
ADDRESS_QUESTIONS = ("address", "house", "landmark", "pincode")


def ring(t):
    """The desk places the call. The agent may speak again, until the call ends."""
    t.set(stage="needs_slot" if t.c["stage"] == "needs_slot" else "open", human_by=None, attention=None, outcome=None if t.c["outcome"] == "no_reply" else t.c["outcome"], asked=t.c["asked"] or "start")
    t.event("call_started", "", "human")
    agent.save(t)


def opening(t):
    """The first words, once the customer picks up."""
    t.event("call_answered", "", "customer")
    question = say(f"open_{agent.reason(t.ndr)}", t.c["lang"])
    needs_address = agent.reason(t.ndr) == "ADDRESS_ISSUE" and not t.booked()
    text = " ".join([say("call_hello", t.c["lang"], **t.facts()), say("call_address", t.c["lang"]) if needs_address else question])
    t.replies = [question if needs_address else text]      # an address question is also sent as a chat message
    t.set(asked="address" if needs_address else "start")
    agent.save(t)
    return {"speak": speakable(text, t.c["lang"]), "lang": t.c["lang"], "end": needs_address, "asked": "day"}


def answer(conv_id, text, via="typed"):
    """One thing the customer said on the phone. `via` is kept so we can see how often speech really works."""
    row = db.one("select tenant_id, awb from conversations where id=%s", conv_id)
    db.run("insert into events (tenant_id, awb, conversation_id, actor, kind, detail) values (%s,%s,%s,'customer','call_input',%s)",
           row["tenant_id"], row["awb"], conv_id, via if via in ("spoken", "button") else "typed")
    replies = agent.handle(conv_id, text)
    c = db.one("select stage, asked, lang from conversations where id=%s", conv_id)
    if c["asked"] in ADDRESS_QUESTIONS and c["stage"] in agent.LIVE_STAGES:
        return {"speak": say("call_address", c["lang"]), "lang": c["lang"], "end": True}
    if c["asked"] == "confirm" and c["stage"] == "confirming":
        replies = [*replies, say("call_confirm", c["lang"])]
    return {"speak": speakable(" ".join(replies), c["lang"]), "lang": c["lang"], "end": c["stage"] not in agent.LIVE_STAGES, "asked": c["asked"]}


def hang_up(t):
    """The call is over. If nothing was settled, a person takes it from here."""
    if t.c["stage"] in agent.LIVE_STAGES and t.c["asked"] not in ADDRESS_QUESTIONS:
        t.set(stage="human", outcome=t.c["outcome"] or "no_reply")
        t.attention("The voice call did not settle this: call the customer")
    t.event("call_ended", "", "system")
    agent.save(t)


def speakable(text, lang):
    """Nobody wants to hear a web address read out."""
    out = []
    for line in text.split("\n"):
        out.append(say("call_link", lang) if "http" in line else line)
    return re.sub(r"\s+", " ", re.sub(r"₹(\d+)", rf"\1 {RUPEES.get(lang, 'rupees')}", " ".join(out))).strip()
