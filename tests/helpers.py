from datetime import datetime

from app import agent, db, ingest
from app.config import IST
from app.tms import TmsClient
from tests.fake_tms import FakeTms

NOW = datetime(2026, 12, 22, 9, 30, tzinfo=IST)              # a Tuesday


class NoLimit:
    def try_take(self):
        return 0


def tms_client(tms, deadline_s=50):
    clock = [0.0]
    c = TmsClient("fake", limiter=NoLimit(), http=tms.client(), sleep=lambda s: clock.__setitem__(0, clock[0] + s),
                  clock=lambda: clock[0], deadline_s=deadline_s)
    c.slept = clock
    return c


class Chat:
    """A customer talking to the real agent over a fake TMS."""

    def __init__(self, reason="CUSTOMER_NOT_REACHABLE", lang="en", now=NOW, source="eval", tms=None, awb="A1", **ndr):
        self.tms, self.now, self.awb = tms or FakeTms(today=now.date()), now, awb
        n = self.tms.add(awb, reason, lang, **ndr)
        self.tenant = ingest.ensure_tenant("fake", "fake")
        ingest.save_ndr(self.tenant, n)
        self.client = tms_client(self.tms)
        c, self.opening = agent.start(self.tenant, ingest.load_ndr(self.tenant, n["ndr_id"]), source, self.client, now)
        self.id = c["id"]

    def say(self, *texts):
        for t in texts:
            out = agent.handle(self.id, t, self.now, self.client)
        return " ".join(out)

    @property
    def conv(self):
        return db.one("select * from conversations where id=%s", self.id)

    @property
    def ship(self):
        return self.tms.ships[self.awb]

    def bookings(self):
        return len(self.tms.events(self.awb, "REATTEMPT_SCHEDULED"))
