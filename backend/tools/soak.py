"""快进长跑：无界面运行若干仿真小时，每小时核对一次产量、数据库、库存和任务是否一致。

  python tools/soak.py 24                     # 默认参数，约 6 分钟
  python tools/soak.py 24 tool_life=50        # 指定工艺参数

使用临时数据库，不影响 data 目录。遇到停机时自动复位并继续。任一核对失败时返回码为 1。
"""
from __future__ import annotations

import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.runtime import Runtime  # noqa: E402


def check(r: Runtime) -> list[str]:
    """返回不一致的项目，空列表表示全部吻合。"""
    r.db.flush()
    s, rack = r.stats, r.prog.crane.rack
    parts = r.db.query("SELECT count(*) n FROM parts")[0]["n"]
    inv = r.db.query("SELECT coalesce(sum(qty),0) q, count(*) n FROM inventory")[0]
    done = sum(o["good"] + o["rework"] + o["scrap"] for o in r.orders.orders.values())
    out = []
    if parts != s.total:
        out.append(f"质量记录 {parts} 条，统计 {s.total} 件")
    if s.stored - s.shipped != inv["q"]:
        out.append(f"入库减出库 {s.stored - s.shipped} 件，库存 {inv['q']} 件")
    if inv["n"] != len(rack) or abs(len(rack) - len(r.plant.rack)) > 1:      # 出库途中的一箱允许相差
        out.append(f"料箱数：数据库 {inv['n']}，PLC {len(rack)}，现场 {len(r.plant.rack)}")
    if not 0 <= s.total - done <= 2:                                          # 已检测、尚未分拣的在制品
        out.append(f"任务合计 {done} 件，统计 {s.total} 件")
    if not 0 <= s.ok - s.stored <= 12:                                        # 尚未入库的料箱
        out.append(f"合格 {s.ok} 件，入库 {s.stored} 件")
    return out


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    hours = int(sys.argv[1])
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        r = Runtime(Path(tmp) / "soak.db", "virtual")
        p, stops, bad, made = r.prog, Counter(), 0, 0
        r.step()
        if len(sys.argv) > 2:
            r.set_params({k: float(v) for k, v in (a.split("=") for a in sys.argv[2:])})
        p.cmd_reset()
        begin, per_hour = time.time(), round(3600 / r.dt)
        for n in range(1, hours * per_hour + 1):
            r.step()
            if n % 50 == 0:
                r._logs.clear()                # 正常运行时由推送线程取走
                if p.state == "idle":
                    p.cmd_start()
                elif p.state == "fault":
                    stops.update(a["code"] for a in p.alarms.list() if a["level"] == "fault")
                    p.cmd_reset()
                if sum(o["status"] == "waiting" for o in r.orders.orders.values()) < 2:
                    made += 1
                    r.orders.create(made % 3 + 1, 60)
            if n % per_hour == 0:
                errors, s = check(r), r.stats
                bad += bool(errors)
                print(f"{n // per_hour:4d} h  产量 {s.total}  合格率 {s.yield_rate:.1%}  节拍 {s.takt:.1f} s  库存 {len(p.crane.rack)} 箱  "
                      f"停机 {dict(stops) or 0}  用时 {time.time() - begin:.0f} s  {'；'.join(errors) or '核对一致'}", flush=True)
        r.db.close()
    print("失败" if bad else "通过")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
