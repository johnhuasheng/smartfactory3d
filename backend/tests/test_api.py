import json
import time

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.runtime import Runtime


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(Runtime(tmp_path / "api.db", "virtual"))) as c:
        yield c


def test_rest_and_websocket(client):
    cfg = client.get("/api/config").json()
    assert len(cfg["tags"]) > 100 and cfg["driver"]["name"] == "virtual"
    assert client.post("/api/control/start").status_code == 409
    assert client.post("/api/control/reset").status_code == 200
    assert client.post("/api/sim/speed", json={"speed": 10}).status_code == 200
    time.sleep(0.8)
    r = client.post("/api/control/start")
    assert r.status_code == 200, r.text
    seen = {}
    with client.websocket_connect("/ws") as ws:
        for _ in range(120):
            m = json.loads(ws.receive_text())
            seen[m["t"]] = m
    assert {"frame", "status", "orders", "params", "warehouse"} <= set(seen)
    assert seen["status"]["state"] == "run" and seen["frame"]["parts"]
    assert client.post("/api/orders", json={"product": 9, "qty": 1}).status_code == 400
    assert client.post("/api/orders", json={"product": 1, "qty": 5}).json()["data"]["status"] == "waiting"
    assert client.post("/api/params", json={"feed_override": 110}).status_code == 200
    assert client.post("/api/params", json={"feed_override": 999}).status_code == 400
    assert client.post("/api/control/estop").status_code == 200
    time.sleep(0.4)
    assert any(a["code"] == "E001" for a in client.get("/api/alarms").json())
    assert client.get("/api/history?minutes=5").json()
    assert "序列号" in client.get("/api/export/parts.csv").text
    d = client.get("/api/report?by=day&count=7").json()
    assert len(d["rows"]) == 7 and any(x["code"] == "E001" and x["device_name"] for x in d["reasons"])
    assert client.get("/api/report?by=week").status_code == 422
    text = client.get("/api/export/report.csv?by=hour&count=8").text
    assert "合计" in text and "急停按钮已按下" in text
