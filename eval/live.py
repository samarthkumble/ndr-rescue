"""Scores conversations that were played against the DEPLOYED app and the real TMS sandbox.

    python -m eval.live eval/heldout2.jsonl results.json [--today 2026-12-22]

results.json holds, for each conversation: what was said, our final state, and the shipment as the TMS shows it.
"""
import json
import re
import statistics
import sys
from datetime import datetime

from app.config import IST
from eval.run import check


def rows_of(path):
    text = open(path, encoding="utf-8").read()
    try:
        data = json.loads(text)
    except ValueError:
        data = json.loads(text[text.index("["): text.rindex("]") + 1])
    while isinstance(data, dict):
        data = data.get("result") or data.get("rows")
        if isinstance(data, str):
            data = json.loads(re.search(r"<untrusted-data-[^>]+>\n(\[.*\])\n</untrusted", data, re.S).group(1))
    return data


def main(gold_file, result_file, today):
    now = datetime.fromisoformat(today).replace(hour=12, tzinfo=IST)
    gold = {g["conversation_id"]: g for g in map(json.loads, open(gold_file, encoding="utf-8"))}
    good, seconds, ai, visits = 0, [], [], 0
    results = rows_of(result_file)
    for r in results:
        g = gold[r["cid"]]
        said = []
        for turn in r["said"]:
            if "customer" in turn:
                said.append(("customer", turn["customer"]))
            said += [("agent", m["text"]) for m in turn["agent"] or []]
            seconds.append(float(turn["sec"]))
        bad = [f"HTTP {t['s']}" for t in r["said"] if t["s"] != 200] or check(g, now, r["ship"], r["conv"], said)
        if g["gold"].get("any_language"):
            bad = [b for b in bad if not b.startswith("replied in")]
        if g["gold"]["action"] == "wrong_number" and r["conv"]["outcome"] != "wrong_number":
            bad.append(f"outcome {r['conv']['outcome']}")
        good += not bad
        visits += sum(e["event"] == "REATTEMPT_SCHEDULED" for e in r["ship"]["timeline"])
        ai += r["ai"] or []
        if bad:
            print(f"✗ {r['cid']} {g['language']} {g['gold']['action']}: {'; '.join(bad)}")
            print("".join(f"    {w}: {m}\n" for w, m in said[1:]))
    print(f"{good}/{len(results)} = {good / len(results):.0%} correct in the TMS")
    print(f"reply time: median {statistics.median(seconds)} s, slowest {max(seconds)} s over {len(seconds)} replies")
    print(f"AI: {len(ai)} calls, {sum(not a['ok'] for a in ai)} failed, {sum(a['in'] for a in ai)} tokens in, {sum(a['out'] for a in ai)} out")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[4] if len(sys.argv) > 4 else datetime.now(IST).date().isoformat())
