"""通信驱动联调检查：启动虚拟现场服务器，PLC 程序经真实网络协议控制它，直到完成 2 件检测。

  python tools/comm_check.py modbus
  python tools/comm_check.py opcua

需先安装 requirements-comm.txt。约 1 分钟，成功时返回码为 0。
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.runtime import Runtime  # noqa: E402

PORTS = {"modbus": 5020, "opcua": 4841}


def main() -> int:
    kind = sys.argv[1] if len(sys.argv) > 1 else ""
    if kind not in PORTS:
        print(__doc__)
        return 2
    port = PORTS[kind]
    server = subprocess.Popen([sys.executable, str(BACKEND / "tools/plant_server.py"), kind, "--port", str(port)])
    runtime = None
    try:
        time.sleep(3)
        if kind == "modbus":
            from app.drivers.modbus_tcp import ModbusTcpDriver
            driver = ModbusTcpDriver("127.0.0.1", port)
        else:
            from app.drivers.opcua import OpcUaDriver
            driver = OpcUaDriver(f"opc.tcp://127.0.0.1:{port}/smartfactory/", "ns=2;s=SmartFactory.{name}")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            runtime = Runtime(Path(tmp) / "check.db", driver)
            runtime.start()
            time.sleep(3)
            print("连接状态：", driver.status())
            if not driver.connected:
                return 1
            print("复位：", runtime.call(runtime.prog.cmd_reset).result(3))
            time.sleep(3)
            print("启动：", runtime.call(runtime.prog.cmd_start).result(3))
            start = time.time()
            while time.time() - start < 90 and runtime.stats.total < 2:
                time.sleep(1)
            ok = runtime.stats.total >= 2
            print(f"{'通过' if ok else '失败'}：{time.time() - start:.0f} 秒内检测 {runtime.stats.total} 件，产线状态 {runtime.prog.state}，报警 {runtime.prog.alarms.list()}")
            runtime.stop()
            runtime = None
            return 0 if ok else 1
    finally:
        if runtime:
            runtime.stop()
        server.terminate()


if __name__ == "__main__":
    sys.exit(main())
