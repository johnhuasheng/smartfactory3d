# SmartFactory 3D

工业级 3D 智能工厂数字孪生系统，个人项目，用户用简体中文沟通。虚拟工厂由虚拟 PLC 按扫描周期控制，浏览器中的三维画面、曲线和报表反映同一份仿真状态。

改动历史见 `docs/更新记录.md`，每次改动都要补记。首次接手请先读 `docs/项目交接.md`（来龙去脉、决策、踩过的坑、后续方向）。需求原文在 `docs/原始需求.md`，使用说明在 `README.md`。

## 必须遵守的规则（来自用户的原始需求）

- 生产数据必须来自仿真过程，**禁止用随机数冒充**。合格率由工件实际尺寸偏差与公差比较得出。唯一允许的伪随机是三维材质的表面颗粒纹理。
- 所有按钮必须有实际功能，不做摆设。
- 界面全部使用简体中文，深灰背景，蓝绿色作主强调色。不加无意义的渐变、发光和装饰。
- 默认使用虚拟设备，所有功能不依赖真实硬件。
- 代码保持模块化，便于接入真实 PLC：PLC 程序只读写 I/O 映像，不直接访问虚拟设备。
- 常规开发决策自主完成，不必每一步都等用户确认。用户希望由 Claude 直接操作电脑，尽量不让用户手动下载或搬运文件。

## 结构

- `backend/app/plant/` 虚拟设备物理模型；`layout.py` 是全厂尺寸的唯一来源，前端布局也由它下发
- `backend/app/plc/` 控制程序：`program.py` 主程序，`stations/` 六个工站状态机，`io_map.py` 唯一点位表，`alarms.py`、`params.py`、`manual.py`
- `backend/app/drivers/` virtual / modbus / opcua 三种驱动
- `backend/app/runtime.py` 扫描线程（20 ms）、指令队列、倍速、故障注入、自动补给
- `backend/app/services/`、`api/` 任务、统计、报表（`report.py`）、单件追溯（`trace.py`）、设备保养（`maintenance.py`）、SQLite 记录、REST 与 WebSocket
- `frontend/src/three/` 三维场景，`post.ts` 为环境光遮蔽和地坪反射；`components/`、`tabs/` 界面；`store.ts` 实时状态
- 手机布局：`store.ts` 的 `mobile` 决定，`App.vue` 中 `.handset` 部分；数据页各自有 760px 断点
- 网页在线版：`frontend/src/embed/`（Worker 与通信）、`backend/web/`（入口 `bridge.py`、FastAPI 和 pydantic 精简替身）、`frontend/scripts/build-web.mjs`。`app/` 代码两边共用，`routes.py` 用到新的 FastAPI 特性时要同步补进替身，并在 `tests/test_web.py` 的请求清单中加一条
- 在线版启动：`worker.js` 首次加载后把运行时、源码和 Pyodide 内存快照存入 IndexedDB（键 `kit`，版本取自 `py/manifest.json` 的内容哈希），再次打开直接恢复，失败时自动改为重新下载。快照在 `bridge.boot` 之前生成，此前的模块级代码不能依赖当前时间或随机数。`py/preset.json` 由构建脚本用后端生成，供页面先画出厂房。
- 工站等待步的联锁条件写在 `Station.conditions()`，控制逻辑用 `permitted()` 判断，“程序监视”页显示同一份；新增联锁时只改这里。
- `frontend/dist/` 预构建产物，**必须随源码一起更新**，因为 `start.bat` 直接使用它

其他线程修改运行状态时，必须通过 `Runtime.call()` 排入扫描线程执行。

## 常用命令（Windows，在项目根目录）

以下 `bat` 代码块在 cmd 中执行；Windows PowerShell 5.1 不支持 `&&`，需分行执行。命令行末尾不要加 `::` 注释，它会被当成参数。

```bat
:: 用户的启动方式，端口 8000，数据在 data\
start.bat

:: 开发时另起实例，先设置 SF_DATA_DIR
.venv\Scripts\python run.py --no-browser --port 8100

:: 改前端后必须重新构建（含类型检查）
cd frontend && npm install && npm run build
```

后端测试（92 项，本机约 15 秒）：

```bat
.venv\Scripts\python -m pip install -r backend\requirements-dev.txt
cd backend && ..\.venv\Scripts\python -m pytest -q -n auto
```

全按钮浏览器回归（约 1 分钟，会清线、改参数、注入故障）：

```powershell
# 终端 1：临时数据目录的独立实例
$env:SF_DATA_DIR="$env:TEMP\sf-e2e"; .venv\Scripts\python run.py --no-browser --port 8100
# 终端 2
cd frontend; npm install --no-save playwright; $env:SF_BROWSER="msedge"; node e2e/buttons.mjs
```

在线版构建：`cd frontend && npm run build:web`，产物在 `dist-web/`（不入库）。它发布为用户的私有 Artifact：https://claude.ai/artifact/SvFtQdTZhpW7iKMNU8zXpJ 。更新时把 `dist-web` 全部文件重新发布到同一个 Artifact，并删除旧的 `assets/index-*` 文件，保留 downloads 与 ui 能力声明。

通信联调（各约 1 分钟，需先装好上面的测试依赖）：`.venv\Scripts\python backend\tools\comm_check.py modbus`，以及 `opcua`。

快进长跑（24 仿真小时约 6 分钟，逐小时核对产量、数据库、库存和任务）：`.venv\Scripts\python backend\tools\soak.py 24`。改动 PLC、物理模型、统计或数据库后应运行。

## 工作约定

- 测试一律使用临时 `SF_DATA_DIR` 和 8100 端口。`data\` 是用户的生产数据，不要清空或拿来做测试。
- 8000 端口上可能是用户正在使用的实例，停止前先询问。
- 改界面后要截图查看，至少覆盖 1920×1080、1366×768 和手机竖屏 390×844。
- 改 PLC 或物理模型后跑后端测试；改界面交互后跑浏览器回归；改驱动后跑通信联调。
- `start.bat` 只能包含 ASCII 字符，并保持 CRLF 换行。
- 如实说明没有验证过的内容。不要声称已连接过真实 PLC。
- 急停、安全门等只是仿真。接真实设备时安全功能必须由硬件回路实现。
- 本机 Git 仓库用于退回改动，每完成并验证一项改动就提交一次；不要添加远程地址或推送，除非用户要求。
