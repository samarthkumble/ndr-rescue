"""A stand-in for the TMS that copies the behaviour we measured on the real sandbox on 22 Dec 2026,
including its mistakes (see docs/tms_notes.md), plus the failures the brief warns about."""
import json
import random
from datetime import date, datetime, timedelta, timezone

import httpx

IST = timezone(timedelta(hours=5, minutes=30))


class FakeTms:
    def __init__(self, today=None, lose=0.0, fail=0.0, seed=1):
        self.today = today or datetime.now(IST).date()
        self.lose, self.fail = lose, fail                  # lose: the write works but the answer never arrives
        self.random = random.Random(seed)
        self.ships, self.ndrs, self.keys, self.calls, self.script = {}, [], {}, [], []

    def client(self):
        return httpx.Client(base_url="http://tms", transport=httpx.MockTransport(self.handle))

    def add(self, awb, reason="CUSTOMER_NOT_REACHABLE", lang="en", city="Mumbai", brand="Plum", phone="9167021521", attempted_at="2026-12-22T05:00:00Z"):
        address = {"line1": "108, Civil Lines", "city": city, "pincode": "400013"}
        n = {"ndr_id": "N" + awb, "awb": awb, "brand": brand, "reason_code": reason, "courier_remark": "x", "attempt_no": 1,
             "attempted_at": attempted_at, "payment_mode": "COD", "cod_amount": 399,
             "customer": {"name": "Asha Rao", "phone": phone, "preferred_language": lang}, "address": address,
             "items": [{"sku": "S1", "name": "Kurta", "qty": 1}]}
        self.ndrs.append(n)
        self.ships[awb] = {"awb": awb, "brand": brand, "status": "NDR", "payment_mode": "COD", "cod_amount": 399, "address": dict(address),
                           "next_attempt": None, "opted_out": False, "timeline": [{"event": "DELIVERY_FAILED", "detail": reason}]}
        return n

    def events(self, awb, kind):
        return [e for e in self.ships[awb]["timeline"] if e["event"] == kind]

    def handle(self, req: httpx.Request) -> httpx.Response:
        path, method = req.url.path, req.method
        self.calls.append((method, path))
        step = self.script.pop(0) if self.script else None  # force a failure: "500", "lost", "429", "drop"
        if step == "429":
            return httpx.Response(429, headers={"Retry-After": "3"}, json={"error": {"code": "RATE_LIMITED"}})
        if step == "drop":
            raise httpx.ConnectError("dropped before it arrived")
        if step == "500" or (step is None and self.random.random() < self.fail):
            return httpx.Response(500, json={"error": {"code": "INTERNAL", "message": "Upstream timeout"}})
        res = self.answer(method, path, req)
        if method == "POST" and res.status_code == 200 and (step == "lost" or (step is None and self.random.random() < self.lose)):
            raise httpx.ReadTimeout("the write worked but the answer was lost")
        return res

    def answer(self, method, path, req):
        def err(status, code):
            return httpx.Response(status, json={"error": {"code": code, "message": code}})
        parts = path.strip("/").split("/")
        if parts[1] == "ndr":
            q = dict(req.url.params)
            if "awb" in q:
                rows = [n for n in self.ndrs if n["awb"] == q["awb"]]
                return httpx.Response(200, json={"data": rows, "next_page": None})
            page, per = int(q.get("page", 1)), int(q.get("per_page", 50))
            rows = self.ndrs[(page - 1) * per: page * per]
            return httpx.Response(200, json={"data": rows, "total": len(self.ndrs), "next_page": page + 1 if page * per < len(self.ndrs) else None})
        if parts[1] == "pincodes":
            p = parts[2]
            ok = len(p) == 6 and p.isdigit()
            return httpx.Response(200, json={"pincode": p, "valid": ok, "serviceable": ok and p[:3] in ("400", "110", "560", "302", "411", "641", "226", "500", "600", "800")})
        s = self.ships.get(parts[2])
        if s is None:
            return err(404, "NOT_FOUND")
        if method == "GET":
            return httpx.Response(200, json=s)
        key, body, action = req.headers.get("Idempotency-Key"), json.loads(req.content or b"{}"), parts[3]
        if key and key in self.keys:
            return httpx.Response(200, json=self.keys[key])  # measured: even if the body is different
        if s["opted_out"] and action != "opt-out":
            return err(409, "OPTED_OUT")
        log = s["timeline"].append
        if action == "reattempt":
            d = date.fromisoformat(body["date"])
            if not self.today <= d <= self.today + timedelta(days=3) or d.weekday() == 6:
                return err(422, "BAD_DATE")
            if body["slot"] not in ("morning", "afternoon", "evening"):
                return err(422, "BAD_SLOT")
            s.update(next_attempt={"date": body["date"], "slot": body["slot"]}, status="REATTEMPT_SCHEDULED")
            log({"event": "REATTEMPT_SCHEDULED", "detail": f"{body['date']} {body['slot']}"})
        elif action == "address":
            if not body.get("line1"):
                return err(422, "BAD_ADDRESS")
            if body["pincode"][:3] not in ("400", "110", "560", "302", "411", "641", "226", "500", "600", "800"):
                return err(422, "NOT_SERVICEABLE")
            s["address"] = body
            log({"event": "ADDRESS_UPDATED", "detail": body["pincode"]})
        elif action == "payment-mode":
            s.update(payment_mode="PREPAID_PENDING", payment_link=f"https://pay.dellivery.example/{s['awb']}")
            log({"event": "PAYMENT_LINK_SENT"})
        elif action == "rto":
            s.update(status="RTO_CONFIRMED", next_attempt=None)
            log({"event": "RTO_CONFIRMED"})
        elif action == "opt-out":
            s["opted_out"] = True
            log({"event": "CUSTOMER_OPTED_OUT"})
        out = json.loads(json.dumps({k: v for k, v in s.items() if k != "timeline"}))
        if key:
            self.keys[key] = out
        return httpx.Response(200, json=out)
