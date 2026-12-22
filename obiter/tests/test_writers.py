import pytest

from obiter.answer.writers import GaveUp, with_retries


class Busy(Exception):
    pass


class FakeTime:
    def __init__(self):
        self.now = 0.0
        self.waits = []

    def clock(self):
        return self.now

    def sleep(self, s):
        self.waits.append(s)
        self.now += s


def flaky(fail_times):
    calls = {"n": 0}

    def call(prompt):
        calls["n"] += 1
        if calls["n"] <= fail_times:
            raise Busy()
        return f"answer to {prompt}"

    return call


def test_default_gives_up_after_retries():
    t = FakeTime()
    w = with_retries(flaky(10), lambda e: isinstance(e, Busy), retries=2, clock=t.clock, sleep=t.sleep)
    with pytest.raises(Busy):
        w("q")
    assert t.waits == [5, 10]


def test_patient_keeps_going_with_capped_waits():
    t = FakeTime()
    w = with_retries(flaky(8), lambda e: isinstance(e, Busy), patience_s=3600, max_wait=300,
                     clock=t.clock, sleep=t.sleep)
    assert w("q") == "answer to q"
    assert t.waits == [5, 10, 20, 40, 80, 160, 300, 300]


def test_patient_stops_at_the_deadline():
    t = FakeTime()
    w = with_retries(flaky(100), lambda e: isinstance(e, Busy), patience_s=600, max_wait=300,
                     clock=t.clock, sleep=t.sleep)
    with pytest.raises(GaveUp):
        w("q")
    assert t.now <= 600


def test_other_errors_are_not_retried():
    t = FakeTime()

    def bad(prompt):
        raise ValueError("bad key")

    w = with_retries(bad, lambda e: isinstance(e, Busy), patience_s=600, clock=t.clock, sleep=t.sleep)
    with pytest.raises(ValueError):
        w("q")
    assert t.waits == []
