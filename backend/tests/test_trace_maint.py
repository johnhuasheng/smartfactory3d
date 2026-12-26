"""单件追溯与设备保养。"""
import pytest

from app.runtime import Runtime
from app.services import trace


def detail(sim, sn):
    sim.r.db.flush()
    return trace.detail(sim.r.db, sn, sim.p.now)


def test_trace_full_route(sim):
    sim.start()
    assert sim.run(400, lambda: sim.r.stats.stored >= 4)
    sim.run(1)
    d = detail(sim, 1)
    assert [s["text"] for s in d["steps"]] == ["坯料上线", "进入加工位", "夹紧关门，开始加工", "加工完成", "检测合格", "机器人抓取", "装入料箱", "入库"]
    t = [s["t"] for s in d["steps"]]
    assert t == sorted(t) and 6 < t[3] - t[2] < 15            # 加工时间与程序的切削时间相符
    assert d["finished"] and d["place"].startswith("立体仓库") and d["seconds"] == pytest.approx(t[-1] - t[0], abs=0.1)
    row = sim.r.db.query("SELECT * FROM trace WHERE sn=1")[0]
    assert 30 < row["load_avg"] <= row["load_max"] < 60 and row["feed"] == 100 and row["slot"] == 1
    slot = (row["col"], row["level"])
    assert 1 in sim.p.crane.rack[slot]["sns"]
    sim.r.request_ship(*slot)
    assert sim.run(200, lambda: sim.r.stats.shipped >= 4)
    sim.run(1)
    d = detail(sim, 1)
    assert d["steps"][-1]["text"] == "出库" and d["place"] == "已出库"
    assert detail(sim, 9999) is None


def test_trace_bad_part_and_alarm(sim):
    sim.start()
    sim.run(5)
    sim.r.set_fault("tool_broken", True)
    assert sim.run(300, lambda: sim.r.stats.rework >= 1)
    sn = sim.r.db.flush() or sim.r.db.query("SELECT sn FROM parts WHERE result='RW'")[0]["sn"]
    sim.r.set_fault("servo", True)
    sim.run(1)
    sim.r.set_fault("servo", False)
    sim.run(1)
    sim.recover()
    sim.run(40)
    d = detail(sim, sn)
    assert d["steps"][-1]["text"] == "放入返修箱" and d["place"] == "返修箱" and d["finished"]
    assert "E401" in {a["code"] for a in d["alarms"]}


def test_trace_clear_and_restart(tmp_path, sim):
    sim.start()
    assert sim.run(200, lambda: len(sim.p.tote.items) >= 2)
    sim.p.cmd_stop()
    assert sim.run(60, lambda: sim.p.state == "stopped")
    sns = [x["sn"] for x in sim.p.tote.items]
    assert sim.r.clear_line()[0]
    sim.run(0.1)
    d = detail(sim, sns[0])
    assert d["steps"][-1]["text"].startswith("清线") and d["place"] == "已移出产线"

    from conftest import Sim
    a = Sim(tmp_path / "x.db")
    a.start()
    assert a.run(200, lambda: a.p.tote.items)
    a.r._save_retain()
    a.r.db.close()
    b = Sim(tmp_path / "x.db")
    assert detail(b, 1)["place"] == "已移出产线"          # 重启后产线为空
    b.r.db.close()


def test_maintenance_counts_match_plant(sim):
    m = sim.r.maint.items
    sim.start()
    assert sim.run(700, lambda: sim.r.stats.total >= 20)
    done = sim.p.cnc.tool_count
    assert m["camera"]["used"] == sim.r.stats.total
    assert m["clamp"]["used"] in (done, done + 1)
    assert m["feed"]["used"] == sim.s.part_no
    assert m["belt1"]["used"] == pytest.approx(sim.s.belts["CV1"].running_hours, rel=0.01)
    assert 0 < m["spindle"]["used"] < m["belt1"]["used"] and m["crane"]["used"] > 0
    left = {x["id"]: x for x in sim.r.maint.list()}["camera"]
    if sim.r.maint.clock >= 600:
        assert 150 < (left["interval"] - left["used"]) / left["hours_left"] < 400     # 每小时测量次数


def test_maintenance_due_and_register(tmp_path, sim):
    with pytest.raises(ValueError):
        sim.r.maint_interval("camera", 1)
    assert sim.r.maint_interval("camera", 10)[0]
    assert not sim.r.maint_done("nope", "")[0]
    sim.start()
    assert sim.run(500, lambda: "W701" in sim.codes())
    assert sim.p.state == "run" and sim.r.stats.total == 10        # 只提示，不停机
    assert not sim.r.maint_done("camera", "")[0]                   # 运行中不能保养
    sim.p.cmd_stop()
    assert sim.run(60, lambda: sim.p.state == "stopped")
    used = sim.r.maint.items["camera"]["used"]
    assert sim.r.maint_done("camera", "更换镜头保护片")[0]
    sim.run(0.1)
    assert "W701" not in sim.codes()
    sim.r.db.flush()
    log = sim.r.maint.log()
    assert log[0]["used"] == used and log[0]["note"] == "更换镜头保护片" and log[0]["device_name"] == "视觉检测站"

    # 重启后用量与周期保持
    path = sim.r.db.path
    total = sim.r.maint.items["feed"]["total"]
    sim.r._save_retain()
    sim.r.db.flush()
    b = Runtime(path, "virtual")
    assert b.maint.items["feed"]["total"] == total and b.maint.items["camera"]["interval"] == 10
    b.db.close()
