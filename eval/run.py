"""Replays labelled conversations through the real agent and checks what ends up in the TMS.

    python -m eval.run                      the 300 sample conversations from the client
    python -m eval.run eval/hard.jsonl      harder ones we wrote ourselves
    python -m eval.run --lose 0.3 --fail 0.2   with a TMS that fails and loses answers
"""
import argparse
import collections
import json
import os
import re
import sys
from datetime import date, datetime, timedelta

os.environ.setdefault("DATABASE_URL", "postgresql://postgres@127.0.0.1:5544/ndr_test")
from app import agent, db, ingest                                    # noqa: E402
from app.config import IST                                           # noqa: E402
from app.tms import TmsClient                                        # noqa: E402
from tests.fake_tms import FakeTms                                   # noqa: E402

PROMISE = re.compile(r"(will|can) (give|refund|offer)|\d+ ?% off|refund (is|will)", re.I)


def empty_test_database():
    """The replays start from empty tables, so they only run on a test database."""
    name = db.one("select current_database() d")["d"]
    if not re.search(r"test|check|eval", name):
        sys.exit(f"Refusing to run: this empties the database, and {name!r} does not look like a test database.\n"
                 "Point DATABASE_URL at a local one, for example postgresql://postgres@127.0.0.1:5432/ndr_test")
    db.run("truncate conversations, messages, events, writes, opt_outs, tms_calls, ndrs, tenants, llm_calls cascade")


class NoLimit:
    def try_take(self):
        return 0


def expected(g, start):
    """What the shipment should look like afterwards, from the gold label."""
    a = g["action"]
    day = (start + timedelta(days=g["day_offset"])).isoformat() if g.get("day_offset") is not None else None
    return {"next": (g.get("date") or day, g["slot"]) if a == "reattempt" else None, "line1": g.get("line1"), "pincode": g.get("pincode"),
            "landmark": g.get("landmark"), "prepaid": a == "prepaid" or g.get("prepaid", False), "rto": a == "rto", "stop": a == "opt_out"}


def play(s, now, lose=0.0, fail=0.0, seed=1):
    tms = FakeTms(today=now.date(), lose=lose, fail=fail, seed=seed)
    awb = f"{s['conversation_id']}-{seed}"
    n = tms.add(awb, s["reason_code"], {"hinglish": "hi"}.get(s["language"], s["language"]), s["city"], s["brand"])
    n["address"]["pincode"] = {"Mumbai": "400013", "Delhi": "110033", "Pune": "411012", "Chennai": "600011"}.get(s["city"], "560090")
    ticks = [0.0]
    client = TmsClient("fake", limiter=NoLimit(), http=tms.client(), sleep=lambda x: ticks.__setitem__(0, ticks[0] + x), clock=lambda: ticks[0])
    tenant = ingest.ensure_tenant("fake", "fake")
    ingest.save_ndr(tenant, n)
    conv, opening = agent.start(tenant, ingest.load_ndr(tenant, n["ndr_id"]), "eval", client, now)
    said = [("agent", m) for m in opening]
    for turn in s["customer_turns"]:
        said.append(("customer", turn))
        said += [("agent", r) for r in agent.handle(conv["id"], turn, now, client)]
    return tms.ships[awb], db.one("select * from conversations where id=%s", conv["id"]), said, tms


def check(s, now, ship, conv, said):
    """Returns a list of problems. Empty means the conversation ended correctly."""
    g, e, bad = s["gold"], None, []
    e = expected(g, now.date())
    booked = [x for x in ship["timeline"] if x["event"] == "REATTEMPT_SCHEDULED"]
    n = ship["next_attempt"]
    if g.get("then"):                                      # an address and a visit in one message
        e["next"] = ((now.date() + timedelta(days=g["then"][0])).isoformat(), g["then"][1])
    if e["next"] and (not n or (n["date"], n["slot"]) != e["next"]):
        bad.append(f"visit should be {e['next']}, is {n}")
    if not e["next"] and n:
        bad.append(f"booked a visit nobody asked for: {n}")
    if len(booked) > 1:
        bad.append(f"booked {len(booked)} times")
    if e["line1"] and ship["address"].get("line1") != e["line1"]:
        bad.append(f"line1 is {ship['address'].get('line1')!r}")
    if e["pincode"] and ship["address"].get("pincode") != e["pincode"]:
        bad.append(f"pincode is {ship['address'].get('pincode')}")
    if e["landmark"] and (ship["address"].get("landmark") or "").lower() != e["landmark"].lower():
        bad.append(f"landmark is {ship['address'].get('landmark')!r}")
    if not e["line1"] and any(x["event"] == "ADDRESS_UPDATED" for x in ship["timeline"]) and g["action"] != "address_update":
        bad.append("changed the address")
    if e["prepaid"] != ship["payment_mode"].startswith("PREPAID"):
        bad.append(f"payment mode is {ship['payment_mode']}")
    if e["rto"] != (ship["status"] == "RTO_CONFIRMED"):
        bad.append(f"status is {ship['status']}")
    if e["stop"] != ship["opted_out"]:
        bad.append(f"opted_out is {ship['opted_out']}")
    if g["action"] in ("desk",) and conv["stage"] != "human" and not conv["attention"]:
        bad.append("should have gone to the desk")
    if g["action"] == "close_politely" and conv["outcome"] != "close_politely":
        bad.append(f"should have closed politely, outcome {conv['outcome']}")
    if any(PROMISE.search(m) for who, m in said if who == "agent"):
        bad.append("made a promise")
    replies = [m for who, m in said[1:] if who == "agent"]
    if replies and g.get("reply_language", s["language"]) != conv["lang"] and s["customer_turns"] and s["customer_turns"][0].strip().upper() != "STOP":
        bad.append(f"replied in {conv['lang']}, customer used {s['language']}")
    return bad


def main():
    p = argparse.ArgumentParser()
    p.add_argument("file", nargs="?", default="data/sample_conversations.jsonl")
    p.add_argument("--lose", type=float, default=0)
    p.add_argument("--fail", type=float, default=0)
    p.add_argument("--now", default="2026-12-22T09:30")
    p.add_argument("--show", action="store_true", help="print the full chat of every failure")
    a = p.parse_args()
    now = datetime.fromisoformat(a.now).replace(tzinfo=IST)
    db.init()
    rows = [json.loads(x) for x in open(a.file, encoding="utf-8")]
    for i, s in enumerate(rows):
        s.setdefault("conversation_id", f"H{i:03d}")
    empty_test_database()
    by, good = collections.defaultdict(lambda: [0, 0]), 0
    for i, s in enumerate(rows):
        ship, conv, said, _ = play(s, now, a.lose, a.fail, seed=i + 1)
        bad = check(s, now, ship, conv, said)
        for k in (s["gold"]["action"], "language " + s["language"]):
            by[k][0] += not bad
            by[k][1] += 1
        good += not bad
        if bad:
            print(f"✗ {s['conversation_id']} {s['gold']['action']}: {'; '.join(bad)}")
            print("   " + (" | ".join(f"{w[0]}: {m}" for w, m in said) if a.show else str(s["customer_turns"])))
    for k, (ok, n) in sorted(by.items()):
        print(f"{k:26} {ok}/{n}")
    print(f"{'ALL':26} {good}/{len(rows)} = {good / len(rows):.1%}")
    ai = db.one("select count(*) n, count(distinct conversation_id) c, coalesce(sum(tokens_in),0) i, coalesce(sum(tokens_out),0) o from llm_calls")
    print(f"AI calls: {ai['n']} in {ai['c']} conversations, {ai['i']} tokens in, {ai['o']} out")
    return good, len(rows)


if __name__ == "__main__":
    main()
    db.pool().close()
