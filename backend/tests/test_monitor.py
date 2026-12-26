"""程序监视数据：显示的联锁条件必须就是控制逻辑实际使用的条件。"""
import json


def test_start_interlock_matches_command(sim):
    def ready():
        return all(ok for _, ok in sim.p.monitor()["start"])

    assert not ready() and not sim.p.cmd_start()[0]          # 未回原点
    sim.p.cmd_reset()
    assert not ready() and not sim.p.cmd_start()[0]          # 复位过程中
    assert sim.run(30, lambda: sim.p.state == "idle")
    assert ready() and sim.p.cmd_start()[0]
    sim.p.cmd_estop(True)
    sim.run(0.1)
    assert not ready() and not sim.p.cmd_start()[0]


def test_step_conditions_and_counters(sim):
    """等待步只在上一周期显示的条件全部满足时离开；计数器与程序内的值一致。"""
    sim.start()
    left = dict.fromkeys(x.name for x in sim.p.stations)
    for _ in range(int(150 / sim.r.dt)):
        before = {x.name: x.step for x in sim.p.stations if x.conditions()}
        seen = {}
        for x in sim.p.stations:                             # 记录本周期判断时的条件值
            def permitted(x=x, real=type(x).permitted):
                seen[x.name] = real(x)
                return seen[x.name]
            x.permitted = permitted
        sim.r.step()
        for x in sim.p.stations:
            if x.name in before and x.step != before[x.name]:
                assert seen[x.name], x.name
                left[x.name] = True
    assert left["feeder"] and left["cnc"] and left["vision"] and left["robot"] and left["tote"]
    m = sim.p.monitor()
    c = {n: v for n, v, _ in m["counters"]}
    assert c["刀具加工件数"] == sim.p.cnc.tool_count > 0 and c["当前任务合格件数"] == sim.p.order["good"] > 0
    assert len(m["timers"]) == len(sim.p.stations) + 5
    json.dumps([m, [x.status() for x in sim.p.stations]])


def test_step_timer_shows_supervision(sim):
    sim.start()
    assert sim.run(60, lambda: sim.p.cnc.step == 2)
    sim.run(0.2)
    name, et, pt = next(t for t in sim.p.monitor()["timers"] if t[0].startswith(sim.p.cnc.title))
    assert 0 < et < pt
