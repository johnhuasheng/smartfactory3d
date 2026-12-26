"""虚拟现场：把虚拟工厂包装成 Modbus TCP 或 OPC UA 服务器，用于在没有硬件时联调通信驱动。

  python tools/plant_server.py modbus            # 监听 127.0.0.1:5020
  python tools/plant_server.py opcua             # 监听 opc.tcp://127.0.0.1:4840/smartfactory/

随后以 SF_DRIVER=modbus 或 SF_DRIVER=opcua 启动主程序，PLC 程序即通过真实网络协议控制虚拟现场。
"""
from __future__ import annotations

import argparse
import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.drivers.modbus_tcp import span  # noqa: E402
from app.plant.plant import Plant  # noqa: E402
from app.plc.io_map import AI, AO, DI, DO, zero_inputs, zero_outputs  # noqa: E402

DT = 0.02


class Field:
    def __init__(self) -> None:
        self.plant = Plant()
        self.i, self.iw = zero_inputs()
        self.q, self.qw = zero_outputs()
        self.plant.read(self.i, self.iw)

    async def run(self) -> None:
        nxt = time.perf_counter()
        while True:
            self.plant.step(DT, self.q, self.qw)
            self.plant.read(self.i, self.iw)
            nxt += DT
            await asyncio.sleep(max(0, nxt - time.perf_counter()))


async def serve_modbus(f: Field, host: str, port: int) -> None:
    from pymodbus.server import ModbusTcpServer
    from pymodbus.simulator import DataType, SimData, SimDevice

    coils, dins, hold, inp = {t.index: t.name for t in DO}, {t.index: t.name for t in DI}, {t.index: t.name for t in AO}, {t.index: t.name for t in AI}

    async def action(fc, start, address, count, regs, values):
        if fc == 2:
            for w in range(len(regs)):          # 每个寄存器打包 16 个离散输入
                regs[w] = sum(1 << b for b in range(16) if f.i.get(dins.get(w * 16 + b), False))
        elif fc == 4:
            for a in range(address, address + count):
                regs[a - start] = f.iw.get(inp.get(a), 0) & 0xFFFF
        elif fc in (5, 15) and values is not None:
            for k, v in enumerate(values):
                if address + k in coils:
                    f.q[coils[address + k]] = bool(v)
        elif fc in (6, 16) and values is not None:
            for k, v in enumerate(values):
                if address + k in hold:
                    f.qw[hold[address + k]] = v - 65536 if v > 32767 else v
        return None

    bits = lambda tags: [SimData(0, count=(sum(span(tags)) + 15) // 16, values=0, datatype=DataType.BITS)]
    words = lambda tags: [SimData(span(tags)[0], count=span(tags)[1], values=0, datatype=DataType.REGISTERS)]
    dev = SimDevice(1, simdata=(bits(DO), bits(DI), words(AO), words(AI)), action=action)
    server = ModbusTcpServer(dev, address=(host, port))
    print(f"虚拟现场已启动：Modbus TCP {host}:{port}", flush=True)
    await asyncio.gather(server.serve_forever(), f.run())


async def serve_opcua(f: Field, url: str) -> None:
    from asyncua import Server, ua

    server = Server()
    await server.init()
    server.set_endpoint(url)
    ns = await server.register_namespace("urn:smartfactory3d")
    root = await server.nodes.objects.add_object(ns, "SmartFactory")
    outs, ins = [], []
    for t in DI + DO + AI + AO:
        typ = ua.VariantType.Boolean if t.kind in ("DI", "DO") else ua.VariantType.Int16
        n = await root.add_variable_with_id(ua.NodeId(f"SmartFactory.{t.name}", ns), ua.QualifiedName(t.name, ns), ua.Variant(False if t.kind in ("DI", "DO") else 0, typ))
        if t.kind in ("DO", "AO"):
            await n.set_writable()
            outs.append((t, n))
        else:
            ins.append((t, n, typ))

    async def sync() -> None:
        last: dict = {}
        while True:
            for t, n in outs:
                (f.q if t.kind == "DO" else f.qw)[t.name] = await n.read_value()
            for t, n, typ in ins:
                v = f.i[t.name] if t.kind == "DI" else f.iw[t.name]
                if last.get(t.name) != v:
                    last[t.name] = v
                    await n.write_value(v, typ)
            await asyncio.sleep(0.02)

    async with server:
        print(f"虚拟现场已启动：OPC UA {url}", flush=True)
        await asyncio.gather(sync(), f.run())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="虚拟现场通信服务器")
    ap.add_argument("protocol", choices=["modbus", "opcua"])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=0)
    a = ap.parse_args()
    fld = Field()
    try:
        if a.protocol == "modbus":
            asyncio.run(serve_modbus(fld, a.host, a.port or 5020))
        else:
            asyncio.run(serve_opcua(fld, f"opc.tcp://{a.host}:{a.port or 4840}/smartfactory/"))
    except KeyboardInterrupt:
        pass
