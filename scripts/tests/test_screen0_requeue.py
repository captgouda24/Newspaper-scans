"""scripts/markets/screen0_requeue.py: which done notes count as a screen-empty verdict, and the tiers.

  python3 scripts/tests/test_screen0_requeue.py      # or: python3 -m pytest scripts/tests/test_screen0_requeue.py
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "markets"))
import screen0_requeue as S  # noqa: E402


def test_screen_all_empty():
    ok = "0 regions after the Haiku screen (8 pages screened, all pages, $0.01316): nothing to read (feeder); lanes.py"
    assert S.screen_all_empty(ok)
    assert not S.screen_all_empty("0 regions after the Haiku screen (0 pages screened, $0): nothing to read (feeder)")
    assert not S.screen_all_empty("0 regions after the Haiku screen (4 pages screened, $0.007): nothing to read (feeder)")
    assert not S.screen_all_empty(ok.replace("; lanes.py", "; OCR ONLY on 2 pages: Haiku screen failed (timeout)"))
    assert not S.screen_all_empty("1 regions; reader 0 min; screen 6 pages (all), 1 local")
    assert not S.screen_all_empty(None)


def test_tiers():
    import pandas as pd
    cov = pd.DataFrame([
        # issue_id, lccn, state, decade, year, read, has_local_report
        ("ML_2010270500_19000120e1", "2010270500", "Nebraska", 1900, 1900, True, False),   # paper-decade with a report: 1
        ("ML_2010270500_19000127e1", "2010270500", "Nebraska", 1900, 1900, True, True),    # has a report: not listed
        ("ML_sn84020107_18950101e1", "sn84020107", "Nebraska", 1890, 1895, True, False),   # before 1910: 2
        ("ML_sn84020107_19150101e1", "sn84020107", "Nebraska", 1910, 1915, True, False),   # later, no report: absent
        ("ML_adv1662_19000405e1", "adv1662", "Nebraska", 1900, 1900, True, False),         # portal: absent
        ("ML_sn85032000_19000101e1", "sn85032000", "Kansas", 1900, 1900, True, False),     # other state: absent
        ("ML_sn84020107_18960101e1", "sn84020107", "Nebraska", 1890, 1896, False, False),  # not read: absent
    ], columns=["issue_id", "lccn", "state", "decade", "year", "read", "has_local_report"])
    assert S.tiers(cov, "Nebraska") == {"ML_2010270500_19000120e1": 1, "ML_sn84020107_18950101e1": 2}


if __name__ == "__main__":
    test_screen_all_empty()
    test_tiers()
    print("ok")
