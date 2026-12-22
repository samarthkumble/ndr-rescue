"""Client for Dellivery's transport system (TMS).

The TMS is slow, limited to 30 calls a minute and sometimes fails. The rule that
matters most is in write(): when we do not know whether a write worked, we LOOK
before we send it again, and we always resend with the same Idempotency-Key.
"""
import hashlib
import random
import time
from urllib.parse import urlencode

import httpx

from . import config, db


class TmsRejected(Exception):
    """The TMS understood us and said no (4xx). Retrying will not help."""

    def __init__(self, status, code, message):
        super().__init__(f"{code}: {message}")
        self.status, self.code, self.message = status, code, message


class TmsUnavailable(Exception):
    """No clear answer before the deadline. The write stays queued."""


def tenant_id(api_key: str) -> str:
    return hashlib.sha256(api_key.encode()).hexdigest()[:24]


class DbLimiter:
    """Shared rate limit. It lives in Postgres because the app can run as several
    copies at once, and all of them use the same TMS key."""

    def __init__(self, tenant, limit, pace_from=None):
        self.tenant, self.limit, self.pace_from = tenant, limit, pace_from or limit

    def try_take(self) -> float:
        """Take one call from the last-60-seconds budget. Returns 0, or seconds to wait.

        The first `pace_from` calls go straight through. After that we spread the rest over the time
        left, so a rush of customers waits a few seconds each instead of one of them waiting a minute."""
        with db.tx() as c:
            c.execute("select pg_advisory_xact_lock(hashtext(%s))", (self.tenant,))
            c.execute("delete from tms_calls where tenant_id=%s and at < clock_timestamp() - interval '61 seconds'",
                      (self.tenant,))
            row = c.execute("select count(*) n, extract(epoch from min(at) + interval '61 seconds' - clock_timestamp()) w, "
                            "extract(epoch from clock_timestamp() - max(at)) since "
                            "from tms_calls where tenant_id=%s", (self.tenant,)).fetchone()
            pause = 0.0
            if self.pace_from <= row["n"] < self.limit:
                pause = float(row["w"]) / (self.limit - row["n"]) - float(row["since"])
            if row["n"] < self.limit and pause <= 0:
                c.execute("insert into tms_calls (tenant_id) values (%s)", (self.tenant,))
                return 0.0
            return max(0.2, pause or float(row["w"]))


def is_applied(action: str, payload: dict, shipment: dict) -> bool:
    """Does the shipment already show the change we wanted to make?"""
    if action == "reattempt":
        n = shipment.get("next_attempt") or {}
        return n.get("date") == payload["date"] and n.get("slot") == payload["slot"]
    if action == "address":
        a = shipment.get("address") or {}
        return a.get("line1") == payload["line1"] and a.get("pincode") == payload["pincode"]
    if action == "prepaid":
        return str(shipment.get("payment_mode", "")).startswith("PREPAID")
    if action == "rto":
        return shipment.get("status") == "RTO_CONFIRMED"
    if action == "opt_out":
        return bool(shipment.get("opted_out"))
    raise ValueError(action)


PATHS = {"reattempt": "reattempt", "address": "address", "prepaid": "payment-mode",
         "rto": "rto", "opt_out": "opt-out"}


class TmsClient:
    def __init__(self, api_key, limiter=None, http=None, sleep=time.sleep, clock=time.monotonic,
                 deadline_s=None, background=False, tester=False):
        self.limiter = limiter or DbLimiter(
            tenant_id(api_key), config.TMS_BACKGROUND_LIMIT if background else config.TMS_TESTER_LIMIT if tester else config.TMS_LIMIT_PER_MIN,
            config.TMS_BACKGROUND_LIMIT)
        self.http = http or httpx.Client(base_url=config.TMS_BASE_URL, timeout=config.TMS_TIMEOUT_S)
        self.headers = {"Authorization": f"Bearer {api_key}"}
        self.sleep, self.clock = sleep, clock
        self.deadline_s = deadline_s or config.TMS_DEADLINE_S

    # -- one HTTP call -----------------------------------------------------
    def _send_once(self, method, path, body, headers, stop_at):
        """Returns (result, wait_seconds, error). Exactly one of them is meaningful."""
        while (wait := self.limiter.try_take()) > 0:
            if self.clock() + wait > stop_at:
                raise TmsUnavailable("rate limit budget used up")
            self.sleep(wait)
        try:
            r = self.http.request(method, path, json=body, headers={**self.headers, **headers})
        except httpx.HTTPError as e:                      # timeout or dropped connection
            return None, 0, f"{type(e).__name__}"
        if r.status_code == 429:
            return None, float(r.headers.get("Retry-After") or 5), "429"
        if r.status_code >= 500:
            return None, 0, f"HTTP {r.status_code}"
        try:
            data = r.json()
        except ValueError:
            return None, 0, "answer was not JSON"
        if r.status_code >= 400:
            err = data.get("error") or {}
            raise TmsRejected(r.status_code, err.get("code", "REJECTED"), err.get("message", ""))
        return data, 0, None

    def _pause(self, attempt, wait, stop_at, why):
        """Exponential backoff with jitter, or the wait the TMS asked for."""
        pause = wait or min(8, 0.4 * 2 ** attempt) * random.uniform(0.6, 1.4)
        if self.clock() + pause > stop_at:
            raise TmsUnavailable(why)
        self.sleep(pause)

    def get(self, path, stop_at=None, **params):
        stop_at = stop_at or self.clock() + self.deadline_s
        query = urlencode(params)
        for attempt in range(8):
            data, wait, err = self._send_once("GET", path + (f"?{query}" if query else ""), None, {}, stop_at)
            if err is None:
                return data
            self._pause(attempt, wait, stop_at, err)
        raise TmsUnavailable(err)

    # -- reads -------------------------------------------------------------
    def shipment(self, awb, stop_at=None):
        return self.get(f"/v1/shipments/{awb}", stop_at)

    def ndr_for(self, awb):
        rows = self.get("/v1/ndr", awb=awb)["data"]
        return rows[0] if rows else None

    def ndr_page(self, page, status="open"):
        return self.get("/v1/ndr", status=status, page=page, per_page=50)

    def pincode(self, pin):
        return self.get(f"/v1/pincodes/{pin}")

    # -- writes ------------------------------------------------------------
    def write(self, awb, action, payload, idem_key):
        """Make one change exactly once. Returns the shipment as the TMS shows it."""
        path, headers = f"/v1/shipments/{awb}/{PATHS[action]}", {"Idempotency-Key": idem_key}
        stop_at = self.clock() + self.deadline_s
        for attempt in range(8):
            data, wait, err = self._send_once("POST", path, payload, headers, stop_at)
            if err is None:
                if not is_applied(action, payload, data):
                    # The TMS answers 200 with the OLD booking if a key is reused. Never trust a bare 200.
                    raise TmsRejected(200, "KEY_CONFLICT", "TMS said OK but shows a different change")
                return data
            self._pause(attempt, wait, stop_at, err)
            if err != "429":                              # we do not know if it worked: look first
                seen = self.shipment(awb, stop_at)
                if is_applied(action, payload, seen):
                    return seen
        raise TmsUnavailable(err)


def create_sandbox_tenant(name="ndr-rescue-demo"):
    for attempt in range(6):
        r = httpx.post(f"{config.TMS_BASE_URL}/v1/sandbox/tenants", json={"name": name}, timeout=20)
        if r.status_code < 300:
            return r.json()["api_key"]
        time.sleep(0.5 * 2 ** attempt)
    raise TmsUnavailable("could not create a sandbox tenant")
