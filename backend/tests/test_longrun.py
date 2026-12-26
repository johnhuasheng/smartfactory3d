"""长时间连续运行的健壮性：数据库占用、扫描异常、断开的请求、慢速客户端与意外退出。"""
import asyncio
import sqlite3
import time

from app.api.ws import QUEUE_MAX, Client
from app.runtime import PURGE_PERIOD, Runtime
from app.services.recorder import HISTORY_KEEP_DAYS, Recorder
from conftest import Sim


def wait(cond, seconds=8.0):
    end = time.time() + seconds
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_writer_keeps_data_while_database_is_locked(tmp_path):
    db = Recorder(tmp_path / "t.db")
    db.flush()
    other = sqlite3.connect(db.path, isolation_level=None)
    db.run("PRAGMA busy_timeout=50")
    db.flush()
    other.execute("BEGIN IMMEDIATE")                  # 其他程序占用数据库
    for i in range(20):
        db.run("INSERT INTO logs(ts,kind,text) VALUES(?,?,?)", (i, "event", str(i)))
    time.sleep(0.6)
    other.execute("ROLLBACK")
    other.close()
    assert wait(lambda: db.query("SELECT count(*) n FROM logs")[0]["n"] == 20)
    db.close()


def test_history_is_purged_while_running(sim):
    old = sim.p.now - (HISTORY_KEEP_DAYS + 1) * 86400
    sim.r.db.run("INSERT INTO logs(ts,kind,text) VALUES(?,?,?)", (old, "event", "过期"))
    sim.r._purge_t = sim.p.now - PURGE_PERIOD
    sim.r.step()
    sim.r.db.flush()
    assert not sim.r.db.query("SELECT * FROM logs WHERE text='过期'")


def test_scan_thread_survives_errors_and_abandoned_requests(tmp_path):
    r = Runtime(tmp_path / "t.db", "virtual")
    abandoned = r.call(lambda: 1)
    abandoned.cancel()                                # 请求超时或页面关闭
    r.start()
    try:
        assert r.call(lambda: 2).result(3) == 2
        original, broken = r.orders.tick, [True]

        def tick():
            if broken[0]:
                raise ZeroDivisionError("测试异常")
            original()

        r.orders.tick = tick
        assert wait(lambda: r.scan_errors > 3)
        assert r.prog.state == "fault" and "E004" in r.prog.alarms.active
        assert not r.prog.Q["CV1"] and not r.prog.Q["ROB_ENABLE"]
        broken[0] = False
        time.sleep(0.1)
        assert r.call(r.prog.cmd_reset).result(3)[0]
        assert wait(lambda: r.prog.state == "idle", 12)
    finally:
        r.stop()


def test_slow_client_never_loses_change_messages():
    async def scenario():
        c = Client(["hello"])
        for i in range(QUEUE_MAX * 3):
            c.put('{"t":"frame","i":%d}' % i)
            if i % 20 == 0:
                c.put('{"t":"orders","i":%d}' % i)
        assert len(c.items) <= QUEUE_MAX
        got = [await c.get() for _ in range(len(c.items))]
        assert got[0] == "hello"
        assert sum(m.startswith('{"t":"orders"') for m in got) == 9
        assert got[-1].endswith("%d}" % (QUEUE_MAX * 3 - 1))        # 最新画面保留

    asyncio.run(scenario())


def test_totals_match_records_after_abrupt_exit(tmp_path):
    path = tmp_path / "t.db"
    s = Sim(path)
    s.start()
    s.run(400)
    clock = s.p.now
    s.r.db.flush()                                    # 未调用 stop()，相当于窗口被直接关闭
    total, stored, shipped = s.r.stats.total, s.r.stats.stored, s.r.stats.shipped
    assert total > 10
    again = Runtime(path, "virtual")
    assert (again.stats.total, again.stats.stored, again.stats.shipped) == (total, stored, shipped)
    assert again.prog.now > clock - 2                 # 快进后的仿真时钟不倒退
    assert again.db.query("SELECT count(*) n FROM parts")[0]["n"] == total
    assert again.prog.sn >= again.db.query("SELECT max(sn) n FROM parts")[0]["n"]
    again.db.close()
    s.r.db.close()
