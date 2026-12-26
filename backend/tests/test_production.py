from conftest import Sim


def test_closed_loop_order_and_mass_balance(sim):
    """完整闭环：上料→加工→检测→分拣→入库，数量必须守恒。"""
    r, p, s = sim.r, sim.p, sim.s
    sim.start()
    assert sim.run(900, lambda: r.orders.orders[1]["status"] == "done")
    o = r.orders.orders[1]
    st = r.stats
    assert o["good"] == o["qty"] == 24
    assert o["released"] == o["good"] + o["rework"] + o["scrap"]
    r.db.flush()
    assert st.total == st.ok + st.rework + st.scrap == len(r.db.query("SELECT 1 FROM parts"))
    # 每一件投料都能在某处找到
    in_totes = sum(t.count for t in s.totes) + (s.crane.tote.count if s.crane.tote else 0) + sum(t.count for t in s.outbound)
    in_rack = sum(t.count for t in s.rack.values())
    in_box = sum(len(b) for b in s.boxes.values())
    on_line = len(s.line) + (s.pushing is not None) + (s.robot.held is not None)
    assert s.part_no == in_totes + in_rack + in_box + on_line
    assert 12 < st.takt < 22


def test_plc_ledger_matches_physical_rack(sim):
    sim.start()
    sim.run(500)
    assert set(sim.p.crane.rack) == set(sim.s.rack) and len(sim.s.rack) >= 4
    for slot, rec in sim.p.crane.rack.items():
        assert rec["qty"] == sim.s.rack[slot].count


def test_simulation_is_deterministic(tmp_path):
    """同样的初始条件得到完全相同的质量数据，证明没有随机数参与。"""
    from tests_util import measured
    assert measured(tmp_path / "a.db") == measured(tmp_path / "b.db")


def test_quality_follows_process(sim):
    """质量来自工艺：放大刀补后尺寸整体偏大，产生返修件。"""
    sim.r.set_params({"tool_comp": 40, "ng_limit": 20})
    sim.start()
    sim.run(150)
    assert sim.r.stats.rework >= 3 and sim.r.stats.ok == 0


def test_tool_change_at_life(sim):
    sim.r.set_params({"tool_life": 5})
    sim.start()
    assert sim.run(200, lambda: sim.p.cnc.step == 7)
    assert sim.run(20, lambda: sim.p.cnc.tool_count == 0) and sim.s.cnc.wear < 0.05


def test_outbound_request(sim):
    sim.start()
    assert sim.run(300, lambda: len(sim.p.crane.rack) == 2)
    slot = next(iter(sim.p.crane.rack))
    assert sim.r.request_ship(*slot)[0]
    assert sim.run(60, lambda: sim.s.shipped_totes == 1)
    assert sim.r.stats.shipped == 4 and not sim.r.request_ship(8, 5)[0]
    sim.r.db.flush()
    assert [m["kind"] for m in sim.r.db.query("SELECT kind FROM movements ORDER BY id")][:3] == ["in", "in", "out"]


def test_waits_for_blanks_then_continues(sim):
    sim.r.set_params({"auto_supply": 0})
    sim.s.magazine = 2
    sim.start()
    sim.run(120)
    assert "W102" in sim.codes() and sim.p.state == "run" and sim.r.stats.total == 2
    sim.r.site_action("refill_blanks")
    assert sim.run(60, lambda: sim.r.stats.total == 3)


def test_automatic_supply_keeps_line_running(sim):
    sim.s.magazine = 5
    sim.start()
    sim.run(400)
    assert sim.r.stats.total > 18 and sim.s.magazine > 20


def test_order_priority_and_cancel(sim):
    o = sim.r.orders
    fast = o.create(2, 2, 1)
    o.cancel(1)
    sim.start()
    sim.run(3)
    assert sim.p.order["id"] == fast["id"]
    assert sim.run(200, lambda: fast["status"] == "done") and fast["good"] == 2
    sim.run(20)
    active = sim.p.order
    o.cancel(active["id"])                       # 运行中结单：在制品流转完成后关闭
    assert sim.run(120, lambda: active["status"] in ("done", "cancelled"))
    assert active["released"] == active["good"] + active["rework"] + active["scrap"]


def test_state_survives_restart(tmp_path):
    from conftest import Sim
    a = Sim(tmp_path / "x.db")
    a.start()
    a.run(300)
    a.r.stop()
    b = Sim(tmp_path / "x.db")
    assert b.r.stats.ok == a.r.stats.ok and set(b.s.rack) == set(a.s.rack) and b.p.sn == a.p.sn
    b.start()
    assert b.run(120, lambda: b.r.stats.total > a.r.stats.total)
    b.r.db.close()


def test_restart_with_cold_spindle_and_worn_tool(tmp_path):
    """停机冷却后用旧刀继续生产：冷机补偿投入时照常运行，关闭时因连续返修而停机。"""
    def restart(comp, blank, tool):
        sim = Sim(tmp_path / f"{comp}-{blank}.db")
        for o in sim.r.orders.list():
            sim.r.orders.cancel(o["id"])
        sim.r.orders.create(3, 50, 5, "")
        sim.r.set_params({"cold_comp": comp, "wear_comp": 0})      # 单独检验冷机补偿
        sim.s.blank_no, sim.p.cnc.tool_count = blank, tool
        sim.s.cnc.temp, sim.s.cnc.wear = 24.0, 0.019 * tool
        sim.start()
        sim.run(170)
        sim.r.db.close()
        return sim.p.state, sim.r.stats.rework

    for blank, tool in ((296, 18), (740, 26)):
        assert restart(0, blank, tool)[0] == "fault"
        state, rework = restart(1, blank, tool)
        assert state == "run" and rework <= 1


def test_wear_compensation_keeps_size_centered(tmp_path):
    """刀具后期尺寸逐渐偏大：磨损补偿投入时保持在公差中部，关闭时明显偏向上偏差。"""
    def late_tool(comp):
        sim = Sim(tmp_path / f"w{comp}.db")
        for o in sim.r.orders.list():
            sim.r.orders.cancel(o["id"])
        sim.r.orders.create(3, 50, 5, "")
        sim.r.set_params({"wear_comp": comp})
        sim.p.cnc.tool_count, sim.s.cnc.wear, sim.s.cnc.temp = 28, 0.017 * 28, 45.0
        sim.start()
        assert sim.run(300, lambda: sim.r.stats.total >= 11)
        sim.r.db.flush()
        devs = [r["dev"] for r in sim.r.db.query("SELECT dev FROM parts")]
        sim.r.db.close()
        return sum(devs) / len(devs)

    on, off = late_tool(1), late_tool(0)
    assert abs(on) < 6 and off > on + 7


def test_wear_compensation_does_not_hide_broken_tool(sim):
    """补偿幅度有上限：刀具接近寿命时崩刃，仍须判为超差并停机。"""
    sim.p.cnc.tool_count, sim.s.cnc.wear = 20, 0.34
    sim.start()
    sim.run(40)
    sim.r.set_fault("tool_broken", True)
    assert sim.run(200, lambda: "E303" in sim.codes()) and sim.p.state == "fault"
