"""OPC UA 客户端驱动。

节点命名默认 ns=2;s=SmartFactory.<变量名>，可用环境变量 SF_OPCUA_NODE_FMT 改为现场命名规则，
占位符：{name} 变量名、{kind} 类型(DI/DO/AI/AO)、{addr} PLC 地址。
"""
from __future__ import annotations

from ..plc.io_map import AI, AO, DI, DO
from .base import PollingDriver


class OpcUaDriver(PollingDriver):
    name, title = "opcua", "OPC UA"

    def __init__(self, url: str, node_fmt: str, period: float = 0.05) -> None:
        super().__init__(period)
        self.url, self.fmt = url, node_fmt
        self.client = None
        self._last: dict = {}

    def open(self) -> None:
        try:
            from asyncua import ua
            from asyncua.sync import Client
        except ImportError as e:
            raise RuntimeError("未安装 asyncua，请执行 pip install -r backend/requirements-comm.txt") from e
        self.ua = ua
        self.client = Client(self.url, timeout=2)
        self.client.connect()
        node = lambda t: self.client.get_node(
            ua.NodeId.from_string(self.fmt.format(name=t.name, kind=t.kind, addr=t.addr)))
        self.inputs = DI + AI
        self.in_nodes = [node(t) for t in self.inputs]
        self.out_nodes = {(t.kind, t.name): node(t) for t in DO + AO}
        self._last = {}

    def close(self) -> None:
        if self.client:
            self.client.disconnect()
            self.client = None

    def exchange(self, q: dict, qw: dict) -> tuple[dict, dict]:
        V = self.ua.VariantType
        # 只写变化量，数据字先于控制位
        for tags, src, typ, conv in ((AO, qw, V.Int16, int), (DO, q, V.Boolean, bool)):
            chg = [(t, conv(src[t.name])) for t in tags if self._last.get((t.kind, t.name)) != conv(src[t.name])]
            if chg:
                self.client.write_data_values([self.out_nodes[(t.kind, t.name)] for t, _ in chg],
                                              [self.ua.DataValue(self.ua.Variant(v, typ)) for _, v in chg])
                self._last.update({(t.kind, t.name): v for t, v in chg})
        vals = self.client.read_values(self.in_nodes)
        i, iw = {}, {}
        for t, v in zip(self.inputs, vals):
            if t.kind == "DI":
                i[t.name] = bool(v)
            else:
                iw[t.name] = int(v)
        return i, iw
