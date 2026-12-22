"""The TMS client under failure. 15 points of the brief, and the reason couriers get penalised."""
import pytest

from app import tms as tms_mod
from app.tms import TmsRejected, TmsUnavailable
from tests.fake_tms import FakeTms
from tests.helpers import NOW, tms_client

DAY = {"date": "2026-12-23", "slot": "evening", "note": None}


def setup(script=(), **kw):
    t = FakeTms(today=NOW.date(), **kw)
    t.add("A1")
    t.script = list(script)
    return t, tms_client(t)


def test_write_whose_answer_was_lost_is_not_sent_twice():
    t, c = setup(["lost"])
    s = c.write("A1", "reattempt", DAY, "k1")
    assert s["next_attempt"] == {"date": "2026-12-23", "slot": "evening"}
    assert len(t.events("A1", "REATTEMPT_SCHEDULED")) == 1
    assert [m for m, _ in t.calls] == ["POST", "GET"]        # it looked instead of sending again


def test_500_before_the_write_happened_is_retried_with_the_same_key():
    t, c = setup(["500"])
    c.write("A1", "reattempt", DAY, "k1")
    assert len(t.events("A1", "REATTEMPT_SCHEDULED")) == 1
    assert list(t.keys) == ["k1"]


def test_many_failures_still_book_once():
    for seed in range(40):
        t, c = setup(lose=0.4, fail=0.3, seed=seed)
        try:
            c.write("A1", "reattempt", DAY, "k1")
        except TmsUnavailable:
            continue
        assert len(t.events("A1", "REATTEMPT_SCHEDULED")) == 1


def test_waits_as_long_as_retry_after_says():
    t, c = setup(["429"])
    c.write("A1", "reattempt", DAY, "k1")
    assert c.slept[0] == 3


def test_gives_up_at_the_deadline():
    t, c = setup(["500"] * 60)
    with pytest.raises(TmsUnavailable):
        c.write("A1", "reattempt", DAY, "k1")


def test_a_clear_no_is_not_retried():
    t, c = setup()
    with pytest.raises(TmsRejected) as e:
        c.write("A1", "address", {"line1": "x", "pincode": "999999"}, "k1")
    assert e.value.code == "NOT_SERVICEABLE" and len(t.calls) == 1


def test_reused_key_with_a_new_slot_is_caught():
    """The real TMS answers 200 and silently keeps the old slot."""
    t, c = setup()
    c.write("A1", "reattempt", DAY, "k1")
    with pytest.raises(TmsRejected) as e:
        c.write("A1", "reattempt", {**DAY, "slot": "morning"}, "k1")
    assert e.value.code == "KEY_CONFLICT"


def test_shared_limiter_never_goes_over_the_limit():
    lim = tms_mod.DbLimiter("t1", 5)
    waits = [lim.try_take() for _ in range(7)]
    assert waits[:5] == [0] * 5 and all(w > 50 for w in waits[5:])


def test_a_rush_is_spread_out_and_never_passes_the_limit():
    """40 calls at once. Before this, call 29 met a wall of almost a minute, which was longer than we waited, and failed."""
    from app import db
    from app.tms import DbLimiter
    lim = DbLimiter("rush", 28, 16)
    assert [lim.try_take() for _ in range(16)] == [0] * 16
    waits = []
    for _ in range(12):
        w = lim.try_take()
        waits.append(w)
        db.run("update tms_calls set at = at - make_interval(secs => %s) where tenant_id='rush'", w + 0.01)   # time passes
        assert lim.try_take() == 0
    assert max(waits) < 8
    assert db.one("select count(*) n from tms_calls where tenant_id='rush' and at > clock_timestamp() - interval '60 seconds'")["n"] <= 28
