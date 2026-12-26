"""SmartFactory 3D 启动器（Windows / macOS / Linux 通用，仅依赖 Python 标准库）。

首次运行自动创建虚拟环境并安装依赖，随后启动服务并打开浏览器。

  python run.py                    默认启动（虚拟设备）
  python run.py --driver modbus    使用 Modbus TCP 驱动（地址见 README）
  python run.py --no-browser       不自动打开浏览器
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
VENV = ROOT / ".venv"
PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
MIRROR = "https://pypi.tuna.tsinghua.edu.cn/simple"

for s in (sys.stdout, sys.stderr):
    if hasattr(s, "reconfigure"):
        s.reconfigure(encoding="utf-8", errors="replace")


def say(msg: str) -> None:
    print(f"[SmartFactory] {msg}", flush=True)


def fail(msg: str) -> None:
    say("启动失败：" + msg)
    sys.exit(1)


def ensure_env(driver: str) -> None:
    """创建虚拟环境；依赖清单变化时重新安装。"""
    files = [BACKEND / "requirements.txt"] + ([BACKEND / "requirements-comm.txt"] if driver != "virtual" else [])
    if not PY.exists():
        say("首次运行，正在创建 Python 虚拟环境…")
        if subprocess.run([sys.executable, "-m", "venv", str(VENV)]).returncode:
            fail("无法创建虚拟环境，请确认 Python 安装完整（需包含 venv 与 pip）")
    stamp = VENV / ".installed"
    done = json.loads(stamp.read_text()) if stamp.exists() else {}
    for f in files:
        digest = hashlib.sha256(f.read_bytes()).hexdigest()
        if done.get(f.name) == digest:
            continue
        say(f"正在安装依赖 {f.name}，首次约需 1 分钟…")
        cmd = [str(PY), "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", str(f)]
        if subprocess.run(cmd).returncode and subprocess.run(cmd + ["-i", MIRROR]).returncode:
            fail("依赖安装失败，请检查网络后重试")
        done[f.name] = digest
        stamp.write_text(json.dumps(done))


def ensure_web() -> None:
    if (ROOT / "frontend/dist/index.html").exists():
        return
    npm = shutil.which("npm")
    if not npm:
        fail("缺少前端构建产物 frontend/dist，且未安装 Node.js，无法自动构建")
    say("正在构建前端…")
    for args in (["install"], ["run", "build"]):
        if subprocess.run([npm, *args], cwd=ROOT / "frontend").returncode:
            fail("前端构建失败")


def alive(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/config", timeout=1) as r:
            return "layout" in json.load(r)
    except Exception:
        return False


def pick_port(first: int) -> int:
    for port in range(first, first + 20):
        with socket.socket() as s:
            if os.name != "nt":            # 避免刚关闭的端口处于 TIME_WAIT 时被误判为占用；Windows 上该选项含义不同
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    fail(f"端口 {first} 到 {first + 19} 均被占用")
    return 0


def main() -> None:
    ap = argparse.ArgumentParser(description="SmartFactory 3D 启动器")
    ap.add_argument("--port", type=int, default=int(os.getenv("SF_PORT", "8000")))
    ap.add_argument("--driver", choices=["virtual", "modbus", "opcua"], default=os.getenv("SF_DRIVER", "virtual"))
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    if sys.version_info < (3, 10):
        fail(f"需要 Python 3.10 或更高版本，当前为 {sys.version.split()[0]}")

    show = lambda p: None if a.no_browser else webbrowser.open(f"http://127.0.0.1:{p}/")
    if alive(a.port):                     # 已有实例运行时直接打开，避免两个进程写同一数据库
        say(f"系统已在运行：http://127.0.0.1:{a.port}/")
        show(a.port)
        return
    ensure_env(a.driver)
    ensure_web()
    port = pick_port(a.port)
    env = {**os.environ, "SF_DRIVER": a.driver, "SF_PORT": str(port), "PYTHONUTF8": "1"}
    say("正在启动仿真服务…")
    proc = subprocess.Popen([str(PY), "-m", "uvicorn", "app.main:app", "--host", os.getenv("SF_HOST", "127.0.0.1"), "--port", str(port),
                             "--log-level", "warning", "--timeout-graceful-shutdown", "2"], cwd=BACKEND, env=env)

    def wait_ready() -> None:
        for _ in range(120):
            if proc.poll() is not None:
                return
            if alive(port):
                say(f"启动完成：http://127.0.0.1:{port}/")
                say("关闭本窗口或按 Ctrl+C 即可停止系统")
                show(port)
                return
            time.sleep(0.5)

    threading.Thread(target=wait_ready, daemon=True).start()
    try:
        code = proc.wait()
    except KeyboardInterrupt:
        say("正在停止并保存数据…")
        try:
            code = proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.terminate()
            code = 0
        code = 0
    if code:
        fail(f"服务异常退出（代码 {code}），请查看上方错误信息")


if __name__ == "__main__":
    main()
