/**
 * 构建网页在线版到 dist-web：前端 + 浏览器内 Python 运行时 + 与桌面版相同的后端源码。
 * 用法：npm run build:web。产物是纯静态文件，可放到任意静态站点。
 */
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { build } from 'vite'

const root = fileURLToPath(new URL('..', import.meta.url)), backend = path.join(root, '../backend'), out = path.join(root, 'dist-web'), py = path.join(out, 'py')
// 供发布平台检索的说明，只用于在线版
const about = '工业 3D 智能工厂数字孪生系统的在线版。页面在浏览器内运行完整的产线仿真：六轴机器人、加工中心、输送线、视觉检测和自动化立体仓库，由 PLC 程序控制，可以启动、停止、急停、注入故障，查看产量、报警、报表、单件追溯和设备保养。深灰色工业控制界面，手机和电脑均可使用。'
const meta = { name: 'about', transformIndexHtml: (html) => html.replace('</title>', `</title>\n    <meta name="claude:search" content="${about}" />`) }
await build({ root, mode: 'web', base: './', plugins: [meta], build: { outDir: out, emptyOutDir: true } })
fs.mkdirSync(py, { recursive: true })

const lib = path.join(root, 'node_modules/pyodide')
for (const f of ['pyodide.mjs', 'pyodide.asm.mjs', 'pyodide.asm.wasm']) fs.copyFileSync(path.join(lib, f), path.join(py, f))
// 不使用任何附加的 Python 包，清单只保留版本信息
fs.writeFileSync(path.join(py, 'pyodide-lock.json'), JSON.stringify({ ...JSON.parse(fs.readFileSync(path.join(lib, 'pyodide-lock.json'), 'utf8')), packages: {} }))
fs.copyFileSync(path.join(root, 'src/embed/worker.js'), path.join(py, 'worker.js'))

/** 每行一个文件的源码清单：[[路径, 内容], …] */
const write = (name, files) => fs.writeFileSync(path.join(py, name), '[\n' + files.map((f) => JSON.stringify(f)).join(',\n') + '\n]\n')

const app = []
const walk = (dir, to) => {
  for (const e of fs.readdirSync(dir, { withFileTypes: true }).sort((a, b) => (a.name < b.name ? -1 : 1))) {
    if (e.isDirectory()) { if (e.name !== '__pycache__') walk(path.join(dir, e.name), `${to}/${e.name}`) }
    else if (e.name.endsWith('.py')) app.push([`${to}/${e.name}`, fs.readFileSync(path.join(dir, e.name), 'utf8')])
  }
}
walk(path.join(backend, 'app'), 'app')
walk(path.join(backend, 'web'), 'web')
write('backend.json', app)

const python = process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3')
write('stdlib.json', JSON.parse(execFileSync(python, [path.join(root, 'scripts/pack-stdlib.py'), path.join(lib, 'python_stdlib.zip')], { maxBuffer: 1 << 28, encoding: 'utf8' })))

// 版本号由内容得出，浏览器据此判断保存在本机的程序是否仍可使用
const parts = ['pyodide.asm.wasm', 'stdlib.json', 'backend.json'], hash = createHash('sha256')
for (const n of [...parts, 'pyodide.asm.mjs', 'worker.js']) hash.update(fs.readFileSync(path.join(py, n)))
fs.writeFileSync(path.join(py, 'manifest.json'), JSON.stringify({ version: hash.digest('hex').slice(0, 16), files: parts.map((name) => ({ name, size: fs.statSync(path.join(py, name)).size })) }))

// 产线配置与设备初始姿态：用同一套后端生成，页面打开时先显示三维厂房
const { loadPyodide } = await import('pyodide')
const vm = await loadPyodide()
for (const [name, src] of app) { const f = '/srv/' + name; vm.FS.mkdirTree(path.posix.dirname(f)); vm.FS.writeFile(f, src) }
fs.writeFileSync(path.join(py, 'preset.json'), vm.runPython('import sys; sys.path[:0] = ["/srv/web", "/srv"]\nimport bridge\nbridge.boot(lambda m: None, ":memory:")\nbridge.preset()'))
const total = (d) => fs.readdirSync(d, { withFileTypes: true }).reduce((a, e) => a + (e.isDirectory() ? total(path.join(d, e.name)) : fs.statSync(path.join(d, e.name)).size), 0)
console.log(`在线版已生成：${out}，共 ${(total(out) / 1048576).toFixed(1)} MB`)
