"""全局路径与运行配置。可通过环境变量覆盖，便于部署到现场工控机。"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("SF_DATA_DIR", ROOT / "data"))
DB_PATH = DATA_DIR / "smartfactory.db"
WEB_DIST = ROOT / "frontend" / "dist"

HOST = os.getenv("SF_HOST", "127.0.0.1")
PORT = int(os.getenv("SF_PORT", "8000"))

# I/O 驱动：virtual（默认，虚拟设备） / modbus / opcua
DRIVER = os.getenv("SF_DRIVER", "virtual").lower()
MODBUS_HOST = os.getenv("SF_MODBUS_HOST", "127.0.0.1")
MODBUS_PORT = int(os.getenv("SF_MODBUS_PORT", "5020"))
MODBUS_UNIT = int(os.getenv("SF_MODBUS_UNIT", "1"))
OPCUA_URL = os.getenv("SF_OPCUA_URL", "opc.tcp://127.0.0.1:4840/smartfactory/")
OPCUA_NODE_FMT = os.getenv("SF_OPCUA_NODE_FMT", "ns=2;s=SmartFactory.{name}")

SCAN_MS = 20           # PLC 扫描周期（毫秒，仿真时间）
FRAME_HZ = 20          # 三维场景状态推送频率
