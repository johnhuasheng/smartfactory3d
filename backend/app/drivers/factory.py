from .. import config
from ..plant.plant import Plant
from .base import IODriver
from .virtual import VirtualDriver


def create_driver(plant: Plant, kind: str = config.DRIVER) -> IODriver:
    if kind == "virtual":
        return VirtualDriver(plant)
    if kind == "modbus":
        from .modbus_tcp import ModbusTcpDriver
        return ModbusTcpDriver(config.MODBUS_HOST, config.MODBUS_PORT, config.MODBUS_UNIT)
    if kind == "opcua":
        from .opcua import OpcUaDriver
        return OpcUaDriver(config.OPCUA_URL, config.OPCUA_NODE_FMT)
    raise ValueError(f"未知 I/O 驱动：{kind}（可选 virtual / modbus / opcua）")
