"""生产报表：各项数据与逐件记录、扫描时长、停机过程一致。"""
import sqlite3
import time

import pytest
from app.plant.machine import PROGRAMS
from app.runtime import AUX_TIME, Runtime
from app.services import report
from conftest import Sim

IDEAL = {k: v["time"] + AUX_TIME for k, v in PROGRAMS.items()}


def build(r, by="hour", count=24):
    r.ledger.flush(r.prog.now)
    r.db.flush()
    return report.build(r.db, r.prog.now, by, count, IDEAL)


def test_report_matches_records(sim):
    t0 = sim.p.now
    sim.start()
    sim.run(600)
    for by, n in (("hour", 24), ("day", 7)):
        d = build(sim.r, by, n)
        t, st = d["total"], sim.r.stats
        assert len(d["rows"]) == n
        assert (t["ok"], t["rework"], t["scrap"]) == (st.ok, st.rework, st.scrap) and t["total"] > 25
        assert sum(r["total"] for r in d["rows"]) == t["total"] == sum(p["ok"] + p["rework"] + p["scrap"] for p in d["products"])
        assert (t["stored"], t["run"]) == (st.stored, pytest.approx(st.run_time, abs=0.2))
        assert sum(t[k] for k in report.TIMES) == pytest.approx(sim.p.now - t0, abs=0.3)
        assert t["energy"] == pytest.approx(st.energy, abs=0.01)
        assert 12 < t["takt"] < 25 and 0.5 < t["oee"] <= 1


def test_stop_reasons_add_up_to_fault_time(sim):
    sim.start()
    sim.run(60)
    for fault, seconds in (("servo", 90), ("belt_jam", 40), ("servo", 30)):
        sim.r.set_fault(fault, True)
        assert sim.run(60, lambda: sim.p.state == "fault")
        sim.run(seconds)
        sim.r.set_fault(fault, False)
        assert sim.run(120, lambda: sim.p.cmd_reset()[0])
        assert sim.run(30, lambda: sim.p.state == "idle")
        sim.p.cmd_start()
        sim.run(20)
    d = build(sim.r)
    by = {x["code"]: x for x in d["reasons"]}
    assert by["E401"]["count"] == 2 and by["E401"]["seconds"] == pytest.approx(120, abs=2)
    assert by["E102"]["count"] == 1 and by["E102"]["seconds"] >= 40
    assert sum(x["seconds"] for x in d["reasons"]) == pytest.approx(d["total"]["fault"], abs=0.5)
    assert d["reasons"][0]["code"] == "E401"


def test_estop_is_one_stop_and_survives_kill(tmp_path):
    s = Sim(tmp_path / "t.db")
    s.start()
    s.run(20)
    s.p.cmd_estop(True)
    s.run(30)
    s.r.db.flush()                                   # 停机途中程序被强制结束
    d = report.build(s.r.db, s.p.now, "hour", 24, IDEAL)
    x, = d["reasons"]
    assert x["code"] == "E001" and x["count"] == 1 and 27 < x["seconds"] <= 30.1
    s.r.db.close()


def test_waiting_without_orders_is_not_production(sim):
    for o in sim.r.orders.list():
        sim.r.orders.cancel(o["id"])
    sim.start()
    sim.run(300)
    d, st = build(sim.r), sim.r.stats
    assert d["total"]["wait"] > 290 and d["total"]["run"] < 10 and st.run_time < 10
    sim.r.orders.create(1, 20, 5, "")
    sim.run(330)
    takt = st.takt
    assert 12 < takt < 22
    sim.run(900)                                     # 任务完成后空等，节拍与综合效率保持不变
    sim.r.orders.create(1, 20, 5, "")
    sim.run(240)
    assert 12 < st.takt < 22 and st.oee()["p"] > 0.6


def test_hours_split_at_the_hour(sim):
    sim.p.now = report.hour_start(sim.p.now) + 3600 - 30
    sim.r.ledger.flush(sim.p.now)
    sim.start()
    sim.run(90)
    d = build(sim.r, "hour", 2)
    a, b = d["rows"]
    assert b["t"] - a["t"] == 3600
    assert sum(b[k] for k in report.TIMES) == pytest.approx(sim.p.now - b["t"], abs=0.1)


def test_existing_database_is_backfilled(tmp_path):
    s = Sim(tmp_path / "t.db")
    s.start()
    s.run(200)
    want = build(s.r)["total"]
    s.r.db.close()
    c = sqlite3.connect(tmp_path / "t.db")            # 旧版本数据库没有这两张表
    c.executescript("DROP TABLE hourly; DROP TABLE stops;")
    c.close()
    r = Runtime(tmp_path / "t.db", "virtual")
    r.db.flush()
    got = report.build(r.db, r.prog.now, "hour", 24, IDEAL)["total"]
    assert got["run"] == pytest.approx(want["run"], abs=4) and got["ok"] == want["ok"]
    assert got["energy"] == pytest.approx(want["energy"], rel=0.1)
    r.db.close()


def test_month_report_is_fast(sim):
    now = sim.p.now
    db = sqlite3.connect(sim.r.db.path)
    db.executemany("INSERT INTO parts VALUES(?,'WO',1,'OK',0,40,1,?,?)", ((10**6 + i, now - i * 18 - 60, now - i * 18) for i in range(140_000)))
    db.commit()
    db.close()
    t = time.perf_counter()
    d = build(sim.r, "day", 30)
    assert time.perf_counter() - t < 2 and d["total"]["total"] > 130_000
