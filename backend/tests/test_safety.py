import pytest


def positions(s):
    return [round(p.x, 4) for p in s.line], [round(a, 3) for a in s.robot.q], round(s.crane.x.pos, 4), s.cnc.progress


def test_start_requires_reset(sim):
    ok, msg = sim.p.cmd_start()
    assert not ok and "复位" in msg


@pytest.mark.parametrize("t", [21.0, 37.0, 44.0, 47.5, 95.0])
def test_estop_freezes_everything_then_resumes(sim, t):
    """在不同工序时刻急停：全部运动停止，复位再启动后继续且不丢件。"""
    p, s = sim.p, sim.s
    sim.start()
    sim.run(t)
    s.estop_pressed = True
    sim.run(1.5)
    assert p.state == "estop" and "E001" in sim.codes() and not p.Q["DRIVE_PWR"]
    a = positions(s)
    sim.run(5)
    assert positions(s) == a
    assert not p.cmd_reset()[0] and not p.cmd_start()[0]
    s.estop_pressed = False
    sim.run(0.5)
    assert p.state == "fault" and not p.cmd_start()[0]
    n = sim.r.stats.total
    sim.recover()
    assert sim.run(120, lambda: sim.r.stats.total >= n + 3) and not p.alarms.has_fault


FAULTS = {"belt_jam": {"E102"}, "s3_dead": {"E201"}, "clamp_stuck": {"E202"}, "tool_broken": {"E303"}, "coolant": {"E204"},
          "camera": {"E302"}, "grip_leak": {"E402"}, "servo": {"E401"}, "door": {"E002"}, "crane": {"E601"}, "air_leak": {"E003"}}


@pytest.mark.parametrize("fault", FAULTS)
def test_fault_detected_and_recovered(sim, fault):
    """注入物理故障 → PLC 仅凭 I/O 诊断并停机 → 排除、复位、启动后恢复生产。"""
    p = sim.p
    if fault == "coolant":                         # 温升会先造成尺寸超差停机，放宽后验证温度保护
        sim.r.set_params({"ng_limit": 20})
    sim.start()
    sim.run(70)
    assert sim.r.set_fault(fault, True)[0]
    assert sim.run(420, lambda: p.state == "fault"), fault
    assert FAULTS[fault] <= sim.codes()
    if fault not in ("s3_dead", "camera", "grip_leak", "clamp_stuck", "tool_broken", "coolant"):
        assert not p.cmd_reset()[0]                # 条件未消失时不允许复位
    sim.r.set_fault(fault, False)
    sim.run(60)
    n = sim.r.stats.total
    sim.recover()
    assert sim.run(150, lambda: sim.r.stats.total >= n + 3), p.alarms.list()


def test_controlled_stop_finishes_actions(sim):
    p = sim.p
    sim.start()
    sim.run(44)
    assert p.cmd_stop()[0] and p.state == "stopping"
    assert sim.run(40, lambda: p.state == "stopped")
    assert not sim.s.robot.busy and not sim.s.cnc.busy and not sim.s.crane.busy
    n = sim.r.stats.total
    assert p.cmd_start()[0]
    assert sim.run(80, lambda: sim.r.stats.total >= n + 2)


def test_manual_interlocks_and_clear(sim):
    p, m = sim.p, sim.p.manual
    sim.start()
    assert not p.cmd_mode("manual")[0]
    sim.run(30)
    p.cmd_stop()
    sim.run(40, lambda: p.state == "stopped")
    assert p.cmd_mode("manual")[0]
    assert not p.cmd_start()[0]
    assert m.switch("CNC_DOOR", True)[0]
    sim.run(2)
    ok, msg = m.switch("CV2", True)
    assert not ok and "联锁" in msg
    m.switch("CNC_DOOR", False)
    sim.run(2)
    assert m.switch("CV1", True)[0]
    sim.run(1)
    assert sim.p.I["CV1_RUN"] and p.track_lost
    # 点动：保持信号中断后自动停止
    q0 = sim.s.robot.q[0]
    m.set_jog(1)
    sim.run(2)
    q1 = sim.s.robot.q[0]
    assert 7 < q1 - q0 < 11
    assert m.run_task("robot_home")[0]
    sim.run(5)
    assert sim.p.I["ROB_HOME"] and m.task is None
    assert m.run_task("crane_goto", col=5, level=3)[0]
    sim.run(12)
    assert abs(sim.s.crane.x.pos - 12.8) < 0.01
    assert p.cmd_mode("auto")[0]
    p.cmd_reset()
    sim.run(20, lambda: p.state == "idle")
    ok, msg = p.cmd_start()
    assert not ok and "清线" in msg
    assert sim.r.clear_line()[0]
    assert not sim.s.line and p.wip == 0
    n = sim.r.stats.total
    sim.recover()
    assert sim.run(90, lambda: sim.r.stats.total >= n + 2)


@pytest.mark.parametrize("t", [25, 48, 75, 82, 92])
def test_clear_line_mid_production(sim, t):
    """任意时刻故障后清线，订单数量仍能正确完成。"""
    p = sim.p
    o = sim.r.orders.create(1, 6, 1)
    sim.start()
    sim.run(t)
    sim.r.set_fault("servo", True)
    sim.run(1)
    sim.r.set_fault("servo", False)
    sim.run(0.1)
    p.cmd_reset()
    sim.run(20, lambda: p.state == "idle")
    assert sim.r.clear_line()[0]
    sim.recover()
    assert sim.run(300, lambda: o["status"] == "done")
    sim.run(40)
    stored = sum(v["qty"] for v in p.crane.rack.values() if v["order"] == o["id"])
    assert stored == 6


def test_force_io(sim):
    assert not sim.r.set_force("DI:ESTOP_OK", True)[0]
    assert sim.r.set_force("DI:MAG_PRESENT", False)[0]
    sim.start()
    sim.run(20)
    assert "W102" in sim.codes() and sim.p.sn == 0
    sim.r.set_force("DI:MAG_PRESENT", None)
    sim.run(5)
    assert sim.p.sn >= 1


def test_param_validation(sim):
    with pytest.raises(ValueError):
        sim.r.set_params({"cv_speed": 9})
    with pytest.raises(ValueError):
        sim.r.set_params({"temp_warn": 80})
    assert sim.r.set_params({"temp_warn": 80, "temp_trip": 90})[0]
