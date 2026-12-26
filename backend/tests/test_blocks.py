from app.plc.blocks import CTU, TOF, TON, RTrig


def test_ton():
    t = TON()
    assert not any(t(True, 0.1, 0.02) for _ in range(4))
    assert t(True, 0.1, 0.02)
    assert not t(False, 0.1, 0.02) and t.et == 0


def test_tof():
    t = TOF()
    assert t(True, 0.05, 0.02)
    assert t(False, 0.05, 0.02) and t(False, 0.05, 0.02)
    assert not t(False, 0.05, 0.02)


def test_ctu_counts_edges_only():
    c = CTU()
    for level in (True, True, False, True):
        c(level, 2)
    assert c.cv == 2 and c.q
    c(False, 2, reset=True)
    assert c.cv == 0 and not c.q


def test_rtrig():
    r = RTrig()
    assert [r(x) for x in (False, True, True, False, True)] == [False, True, False, False, True]
