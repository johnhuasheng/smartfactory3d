"""网页在线版：精简替身与真实 FastAPI 的行为一致，直接写库版本与线程版本的数据一致。"""
import json
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from app.runtime import Runtime

BACKEND = Path(__file__).resolve().parents[1]
CASES = [
    ("GET", "/api/config", None), ("GET", "/api/params", None), ("GET", "/api/orders", None), ("GET", "/api/none", None),
    ("POST", "/api/control/start", None), ("POST", "/api/control/none", None), ("GET", "/api/control/start", None),
    ("POST", "/api/sim/speed", {"speed": 3}), ("POST", "/api/sim/speed", {"speed": "x"}), ("POST", "/api/sim/speed", {}), ("POST", "/api/sim/speed", None),
    ("POST", "/api/orders", {"product": 1, "qty": 5}), ("POST", "/api/orders", {"product": 9, "qty": 5}), ("POST", "/api/orders", {"product": 1, "qty": 2.5}),
    ("PUT", "/api/orders/2/priority", {"priority": 1}), ("POST", "/api/orders/2/pause", None), ("POST", "/api/orders/x/pause", None), ("POST", "/api/orders/2/what", None),
    ("POST", "/api/params", {"feed_override": 110}), ("POST", "/api/params", {"feed_override": 999}), ("POST", "/api/params", {"feed_override": "a"}), ("POST", "/api/params", [1]),
    ("POST", "/api/io/force", {"tag": "DI:MAG_LOW", "value": True}), ("POST", "/api/io/force", {"tag": "AI:CNC_TEMP", "value": 400}), ("POST", "/api/io/force", {"tag": "DI:MAG_LOW", "value": None}),
    ("POST", "/api/io/force", {"tag": "AI:CNC_TEMP"}), ("POST", "/api/manual/jog", {"axis": 7}), ("POST", "/api/manual/jog", {"axis": 1}), ("POST", "/api/manual/switch", {"name": "CV1", "on": True}),
    ("POST", "/api/faults", {"id": "servo", "on": True}), ("POST", "/api/faults", {"id": "nope", "on": 1}), ("POST", "/api/faults", {"id": "servo", "on": False}),
    ("POST", "/api/warehouse/ship", {"col": 1, "level": 1}), ("POST", "/api/alarms/ack", None), ("POST", "/api/alarms/ack?code=E401", None),
    ("PUT", "/api/maintenance/camera/interval", {"interval": 20}), ("PUT", "/api/maintenance/camera/interval", {"interval": 1}), ("POST", "/api/maintenance/camera/done", {"note": "x" * 61}),
    ("POST", "/api/maintenance/camera/done", {"note": "清洁"}), ("POST", "/api/maintenance/none/done", {}), ("GET", "/api/alarms?limit=5&level=fault", None), ("GET", "/api/alarms?limit=a", None),
    ("GET", "/api/history?minutes=1.5", None), ("GET", "/api/parts?limit=5&result=OK", None), ("GET", "/api/parts/1", None), ("GET", "/api/parts/abc", None),
    ("GET", "/api/report?by=day&count=3", None), ("GET", "/api/report?by=week", None), ("GET", "/api/export/none.csv", None),
]
SCRIPT = """
import asyncio, json, sys
sys.path[:0] = [sys.argv[1] + "/web", sys.argv[1]]
import bridge
out = []
bridge.boot(out.append, sys.argv[2])
async def main():
    res = [json.loads(await bridge.request(m, u, None if b is None else json.dumps(b))) for m, u, b in json.load(sys.stdin)]
    run = lambda n: [bridge.cycle(10) for _ in range(n)]
    ask = lambda *a: bridge.request(*a)
    await ask("POST", "/api/control/reset", None); run(60)
    start = json.loads(await ask("POST", "/api/control/start", None)); run(600)
    parts = json.loads(await ask("GET", "/api/parts", None))["body"]
    trace = json.loads(await ask("GET", "/api/parts/1", None))["body"]
    csv = json.loads(await ask("GET", "/api/export/parts.csv", None))["body"]
    kinds = sorted({json.loads(m)["t"] for m in out})
    total = bridge.runtime.stats.total
    bridge.flush(); bridge.runtime.db.close()
    bridge.boot(out.append, sys.argv[2])
    print(json.dumps(dict(res=res, start=start, parts=parts, trace=trace, csv=csv, kinds=kinds, total=total, again=bridge.runtime.stats.total)))
asyncio.run(main())
"""


def shape(v):
    return {k: shape(x) for k, x in v.items()} if isinstance(v, dict) else [shape(v[0])] if isinstance(v, list) and v else type(v).__name__


def test_bridge_matches_fastapi(tmp_path):
    p = subprocess.run([sys.executable, "-c", SCRIPT, str(BACKEND), str(tmp_path / "w.db")], input=json.dumps(CASES), capture_output=True, text=True,
                       encoding="utf-8", timeout=100, env={"PYTHONIOENCODING": "utf-8", "SYSTEMROOT": "C:\\Windows"})
    assert p.returncode == 0, p.stderr[-2000:]
    web = json.loads(p.stdout.strip().splitlines()[-1])
    with TestClient(create_app(Runtime(tmp_path / "s.db", "virtual"))) as c:
        for (method, url, body), got in zip(CASES, web["res"]):
            r = c.request(method, url, json=body)
            assert got["status"] == r.status_code, (method, url, body, got, r.text[:200])
            if r.status_code == 200:
                assert shape(got["body"]) == shape(r.json()) or url.startswith(("/api/history", "/api/alarms", "/api/report")), url
            elif r.status_code in (400, 409):
                assert got["body"] == r.json(), url
    assert web["start"]["status"] == 200 and web["total"] >= 5 and len(web["parts"]) == web["total"] == web["again"]
    assert [s["text"] for s in web["trace"]["steps"]][:4] == ["坯料上线", "进入加工位", "夹紧关门，开始加工", "加工完成"]
    assert web["csv"]["filename"] == "smartfactory_parts.csv" and web["csv"]["text"].count("\n") == web["total"] + 1
    assert {"frame", "status", "orders", "maint", "logs"} <= set(web["kinds"])
