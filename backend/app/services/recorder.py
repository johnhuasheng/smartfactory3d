"""SQLite 持久化。写入由独立线程批量提交，不阻塞 PLC 扫描；读取使用独立只读连接。"""
from __future__ import annotations

import json
import queue
import sqlite3
import threading
import time
from pathlib import Path
from typing import Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS params(key TEXT PRIMARY KEY, value REAL NOT NULL);
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, no TEXT, product INTEGER, qty INTEGER, priority INTEGER,
  note TEXT, status TEXT, closing INTEGER, released INTEGER, good INTEGER, rework INTEGER, scrap INTEGER,
  created REAL, started REAL, finished REAL);
CREATE TABLE IF NOT EXISTS parts(sn INTEGER PRIMARY KEY, order_no TEXT, product INTEGER, result TEXT, dev REAL,
  spindle_temp REAL, tool_count INTEGER, t_in REAL, t_out REAL);
CREATE INDEX IF NOT EXISTS ix_parts_t ON parts(t_out);
CREATE TABLE IF NOT EXISTS alarms(id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT, level TEXT, device TEXT, text TEXT,
  raised REAL, cleared REAL, acked REAL);
CREATE INDEX IF NOT EXISTS ix_alarms_t ON alarms(raised);
CREATE TABLE IF NOT EXISTS history(ts REAL PRIMARY KEY, state TEXT, total INTEGER, ok INTEGER, yield REAL, takt REAL,
  uph REAL, wip INTEGER, temp REAL, load REAL, tool INTEGER, pressure REAL, power REAL, stock INTEGER);
CREATE TABLE IF NOT EXISTS inventory(col INTEGER, level INTEGER, order_id INTEGER, product INTEGER, qty INTEGER,
  sns TEXT, time REAL, PRIMARY KEY(col, level));
CREATE TABLE IF NOT EXISTS movements(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, kind TEXT, col INTEGER, level INTEGER,
  product INTEGER, qty INTEGER);
CREATE TABLE IF NOT EXISTS logs(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, kind TEXT, text TEXT);
CREATE INDEX IF NOT EXISTS ix_logs_t ON logs(ts);
CREATE INDEX IF NOT EXISTS ix_movements_t ON movements(ts);
CREATE TABLE IF NOT EXISTS hourly(t INTEGER PRIMARY KEY, run REAL, wait REAL, fault REAL, idle REAL, energy REAL);
CREATE TABLE IF NOT EXISTS stops(t0 REAL PRIMARY KEY, t1 REAL, code TEXT);
CREATE TABLE IF NOT EXISTS trace(sn INTEGER PRIMARY KEY, t_load REAL, t_cut0 REAL, t_cut1 REAL, load_avg REAL, load_max REAL,
  feed INTEGER, comp INTEGER, retry INTEGER, t_pick REAL, t_place REAL, slot INTEGER, t_store REAL, col INTEGER, level INTEGER,
  t_ship REAL, t_clear REAL);
CREATE TABLE IF NOT EXISTS maint_log(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, item TEXT, used REAL, note TEXT);
"""
ORDER_COLS = ("id", "no", "product", "qty", "priority", "note", "status", "closing", "released", "good", "rework", "scrap",
              "created", "started", "finished")
HISTORY_KEEP_DAYS = 30
BACKLOG_MAX = 100_000      # 数据库长时间不可写时，内存中最多保留的待写条数
# 可恢复的写入故障：数据库被其他程序占用、磁盘已满等，应保留数据并重试
TRANSIENT = ("locked", "busy", "full", "disk i/o", "readonly", "unable to open")


def transient(e: sqlite3.Error) -> bool:
    return isinstance(e, sqlite3.OperationalError) and any(k in str(e).lower() for k in TRANSIENT)


class Recorder:
    def __init__(self, path: Path | str) -> None:
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.q: queue.Queue = queue.Queue()
        with self._connect() as c:
            c.executescript(SCHEMA)
        self._thread = threading.Thread(target=self._writer, name="db-writer", daemon=True)
        self._thread.start()

    def _connect(self, shared: bool = False) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=10, check_same_thread=not shared)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
        return c

    # ---- 写入 ----
    def _writer(self) -> None:
        conn = self._connect()
        stop = False
        while not stop:
            batch = [self.q.get()]
            time.sleep(0.1)
            while not self.q.empty():
                batch.append(self.q.get_nowait())
            stop = None in batch
            rows = [x for x in batch if isinstance(x, tuple)]
            failed = 0
            while not self._commit(conn, rows):
                failed += 1
                if failed == 1:
                    print("[数据库] 暂时无法写入，数据保留在内存中并持续重试")
                if stop and failed >= 3:
                    print(f"[数据库] 退出时仍无法写入，丢失 {len(rows)} 条记录")
                    break
                time.sleep(1)
                while self.q.qsize() > BACKLOG_MAX:      # 丢弃最早的积压，避免内存无限增长
                    x = self.q.get_nowait()
                    if isinstance(x, threading.Event):
                        x.set()
                    elif x is None:
                        stop = True
            else:
                if failed:
                    print("[数据库] 写入已恢复")
            for x in batch:
                if isinstance(x, threading.Event):
                    x.set()
        conn.close()

    @staticmethod
    def _commit(conn: sqlite3.Connection, rows: list[tuple]) -> bool:
        """在一个事务内写入整批数据；遇到可恢复的故障时整批回滚并返回 False。"""
        try:
            with conn:
                for sql, args in rows:
                    try:
                        conn.execute(sql, args)
                    except sqlite3.Error as e:
                        if transient(e):
                            raise
                        print(f"[数据库] 写入失败：{e} | {sql[:80]}")
            return True
        except sqlite3.Error as e:
            if transient(e):
                return False
            print(f"[数据库] 提交失败：{e}")
            return True

    def run(self, sql: str, args: tuple = ()) -> None:
        self.q.put((sql, args))

    def flush(self) -> None:
        ev = threading.Event()
        self.q.put(ev)
        ev.wait(5)

    def close(self) -> None:
        self.q.put(None)
        self._thread.join(5)

    def save_kv(self, key: str, value) -> None:
        self.run("INSERT OR REPLACE INTO kv VALUES(?,?)", (key, json.dumps(value, ensure_ascii=False)))

    def save_param(self, key: str, value: float) -> None:
        self.run("INSERT OR REPLACE INTO params VALUES(?,?)", (key, value))

    def save_order(self, o: dict) -> None:
        self.run(f"INSERT OR REPLACE INTO orders({','.join(ORDER_COLS)}) VALUES({','.join('?' * len(ORDER_COLS))})",
                 tuple(o[c] for c in ORDER_COLS))

    def alarm_event(self, kind: str, code: str, now: float, definition: tuple) -> None:
        lvl, dev, text, _ = definition
        if kind == "raise":
            self.run("INSERT INTO alarms(code,level,device,text,raised) VALUES(?,?,?,?,?)", (code, lvl, dev, text, now))
        else:
            col = "cleared" if kind == "clear" else "acked"
            self.run(f"UPDATE alarms SET {col}=? WHERE id=(SELECT max(id) FROM alarms WHERE code=?)", (now, code))

    def purge(self, now: float) -> None:
        limit = now - HISTORY_KEEP_DAYS * 86400
        self.run("DELETE FROM trace WHERE sn IN (SELECT sn FROM parts WHERE t_out < ?)", (limit,))
        for t, c in (("history", "ts"), ("logs", "ts"), ("alarms", "raised"), ("parts", "t_out"), ("movements", "ts"),
                     ("hourly", "t"), ("stops", "t1")):
            self.run(f"DELETE FROM {t} WHERE {c} < ?", (limit,))

    # ---- 查询 ----
    def query(self, sql: str, args: tuple = ()) -> list[dict]:
        c = self._connect()
        try:
            return [dict(r) for r in c.execute(sql, args)]
        finally:
            c.close()

    def stream(self, sql: str) -> Iterator[sqlite3.Row]:
        """逐行读取，用于导出大表；各行可能由不同的工作线程依次取走。"""
        c = self._connect(shared=True)
        try:
            yield from c.execute(sql)
        finally:
            c.close()

    def load_kv(self, key: str):
        r = self.query("SELECT value FROM kv WHERE key=?", (key,))
        return json.loads(r[0]["value"]) if r else None

    def history(self, since: float, until: float, points: int = 400) -> list[dict]:
        step = max((until - since) / points, 1.0)
        return self.query(
            "SELECT max(ts) ts, max(total) total, max(ok) ok, avg(yield) yield, avg(takt) takt, avg(uph) uph, avg(wip) wip,"
            " avg(temp) temp, avg(load) load, max(tool) tool, avg(pressure) pressure, avg(power) power, max(stock) stock,"
            " state FROM history WHERE ts BETWEEN ? AND ? GROUP BY CAST((ts-?)/? AS INTEGER) ORDER BY ts",
            (since, until, since, step))
