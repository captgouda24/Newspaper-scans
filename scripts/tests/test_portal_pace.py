"""Tests for the adaptive pacing of the portal scrapers (scripts/portal/unt_scrape.py AdaptivePace, get())."""
import os, subprocess, sys, types

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "portal"))
import unt_scrape as U  # noqa: E402


class Fake:
    """subprocess.run stand-in: answers from a list of (code, body, headers); records the sleep requests."""
    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, cmd, **kw):
        code, body, hdr = self.answers.pop(0)
        if "-D" in cmd:
            with open(cmd[cmd.index("-D") + 1], "w") as f:
                f.write(hdr)
        self.calls.append(cmd[-1])
        return types.SimpleNamespace(returncode=0, stdout=body + b"\n" + code)


def run(answers, ad):
    sleeps = []
    old = (subprocess.run, U.time.sleep, U.ADAPT)
    fake = Fake(answers)
    subprocess.run, U.time.sleep, U.ADAPT = fake, sleeps.append, ad
    U._last[0] = 0
    try:
        return U.get("https://x/a"), sleeps, fake
    finally:
        subprocess.run, U.time.sleep, U.ADAPT = old


def test_retry_after_honored_then_success():
    ad = U.AdaptivePace(min_pace=1.0)
    body, sleeps, fake = run([(b"429", b"slow down", "HTTP/1.1 429\r\nRetry-After: 120\r\n"),
                              (b"200", b"ok", "")], ad)
    assert body == b"ok" and len(fake.calls) == 2
    assert max(sleeps) >= 119          # waited for Retry-After before the retry
    assert abs(ad.pace - 2.0 * 0.9) < 1e-9   # doubled on the 429, then one fast 200


def test_persistent_429_blocks():
    ad = U.AdaptivePace(min_pace=1.0)
    try:
        run([(b"429", b"", "")] * 4, ad)
        assert False, "expected Blocked"
    except U.Blocked:
        pass
    assert ad.pace == 16.0


def test_403_blocks_at_once():
    try:
        run([(b"403", b"", "")], U.AdaptivePace())
        assert False
    except U.Blocked:
        pass


def test_fixed_mode_unchanged_429_blocks():
    old = U.PACE
    U.PACE = 0
    try:
        run([(b"429", b"", "")], None)
        assert False
    except U.Blocked:
        pass
    finally:
        U.PACE = old


def test_pace_floor_and_slow_answers():
    ad = U.AdaptivePace(min_pace=1.0, slow=3.0)
    for _ in range(50):
        ad.done(0.5, b"200")
    assert ad.pace == 1.0               # never below the floor
    ad.done(4.0, b"200")
    assert ad.pace == 1.25              # slow answer -> x1.25
    ad.done(0.5, b"500")
    assert ad.pace == 2.5 and ad.errs == 1


def test_occasional_slow_answers_do_not_ratchet():
    ad = U.AdaptivePace(min_pace=1.0, slow=5.0)
    for i in range(1000):
        ad.done(6.0 if i % 5 == 0 else 0.6, b"200")     # 20% slow
    assert ad.pace < 1.6


def test_rest_after_answer():
    ad = U.AdaptivePace(min_pace=1.0, rest=1.0)
    t0 = U.time.time()
    ad.done(5.0, b"200")
    assert ad.next_ok >= t0 + 5.0       # idle at least as long as the server worked


def test_rest_capped_at_old_pace():
    ad = U.AdaptivePace(min_pace=1.0, rest=1.0, rest_cap=3.0)
    U._last[0] = U.time.time() - 2.0      # the request started 2 s ago and took 2 s
    ad.done(2.0, b"200")
    assert ad.next_ok <= U._last[0] + 3.0 + 1e-6
