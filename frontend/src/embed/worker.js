/**
 * 网页在线版的仿真线程：用 Pyodide 在浏览器内运行与桌面版相同的 Python 后端。
 * 本文件由 scripts/build-web.mjs 原样复制到 py/worker.js。
 */
import { loadPyodide } from './pyodide.mjs'

const SCAN = 20 // 扫描周期（毫秒）
const SAVE = 5000 // 自动保存间隔（毫秒），数据较大时放宽到四倍
const post = (m) => self.postMessage(m)
let bridge, py, timer, next = 0, overrun = 0, subscribed = false, outbox = [], saving = false, store = null, pause = 1, ticks = 0

// ---- 本机保存（IndexedDB）；浏览器不允许时只在内存中运行 ----
const openStore = () => new Promise((ok) => {
  try {
    const q = indexedDB.open('smartfactory', 1)
    q.onupgradeneeded = () => q.result.createObjectStore('files')
    q.onsuccess = () => ok(q.result)
    q.onerror = q.onblocked = () => ok(null)
  } catch { ok(null) }
})
const io = (mode, fn) => new Promise((ok, fail) => {
  const q = fn(store.transaction('files', mode).objectStore('files'))
  q.onsuccess = () => ok(q.result)
  q.onerror = () => fail(q.error)
})
async function save() {
  if (!store || !bridge || saving) return
  saving = true
  try {
    bridge.flush()
    const data = py.FS.readFile('/data/smartfactory.db')
    await io('readwrite', (s) => s.put(data, 'db'))
    pause = data.length > 4e6 ? 4 : 1
  } catch (e) { console.log('本机保存失败', e) } finally { saving = false }
}

// ---- 加载 ----
async function download(url, weight, state) {
  const r = await self.realFetch(url)
  if (!r.ok) throw new Error(`文件下载失败（${r.status}）：${url.split('/').pop()}`)
  const reader = r.body.getReader(), parts = []
  let got = 0
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    parts.push(value)
    got += value.length
    state[url] = Math.min(got, weight)
    state.report()
  }
  state[url] = weight
  const out = new Uint8Array(got)
  let at = 0
  for (const p of parts) { out.set(p, at); at += p.length }
  return out
}

/** 把源码清单（每行一个文件）组装为 Python 可直接导入的未压缩包 */
function bundle(files) {
  const enc = new TextEncoder(), table = new Uint32Array(256).map((_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1; return n })
  const crc = (d) => { let c = ~0; for (const b of d) c = table[(c ^ b) & 255] ^ (c >>> 8); return ~c >>> 0 }
  const chunks = [], dir = []
  let at = 0
  const push = (a, u8) => { a.push(u8); return u8.length }
  for (const [name, text] of files) {
    const n = enc.encode(name), d = enc.encode(text), c = crc(d)
    const head = (sig, central) => {
      const v = new DataView(new ArrayBuffer(central ? 46 : 30)), o = central ? 2 : 0
      v.setUint32(0, sig, true)
      if (central) v.setUint16(4, 20, true)
      v.setUint16(4 + o, 20, true); v.setUint16(6 + o, 0x800, true); v.setUint16(12 + o, 0x5a21, true)
      v.setUint32(14 + o, c, true); v.setUint32(18 + o, d.length, true); v.setUint32(22 + o, d.length, true); v.setUint16(26 + o, n.length, true)
      if (central) v.setUint32(42, at, true)
      return new Uint8Array(v.buffer)
    }
    dir.push(head(0x02014b50, true), n)
    at += push(chunks, head(0x04034b50, false)) + push(chunks, n) + push(chunks, d)
  }
  const size = dir.reduce((a, x) => a + x.length, 0), end = new DataView(new ArrayBuffer(22))
  end.setUint32(0, 0x06054b50, true); end.setUint16(8, files.length, true); end.setUint16(10, files.length, true)
  end.setUint32(12, size, true); end.setUint32(16, at, true)
  return new Blob([...chunks, ...dir, new Uint8Array(end.buffer)])
}

/** 下载运行时与源码 */
async function fetchAll(dir, files) {
  const total = files.reduce((a, x) => a + x.size, 0)
  const state = { report() { const got = files.reduce((a, x) => a + (state[dir + x.name] ?? 0), 0); post({ t: 'boot', text: `正在加载仿真程序 ${(got / 1048576).toFixed(1)} / ${(total / 1048576).toFixed(1)} MB`, ratio: (got / total) * 0.8, cached: false }) } }
  const [wasm, lib, app] = await Promise.all(files.map((x) => download(dir + x.name, x.size, state)))
  const text = (u8) => JSON.parse(new TextDecoder().decode(u8))
  return { wasm, zip: bundle(text(lib)), app: text(app) }
}

/**
 * 启动 Python 并载入后端程序。kit.snap 为上次启动后保存的内存快照：有则直接恢复，省去初始化和导入；没有则在载入后生成。
 */
async function launchPython(dir, kit) {
  const wasmUrl = dir + 'pyodide.asm.wasm'
  // 运行时内部按地址取文件，这里直接交给它已有的内容
  self.fetch = (u, o) => {
    const s = String(u?.url ?? u)
    if (s === wasmUrl) return Promise.resolve(new Response(kit.wasm, { headers: { 'Content-Type': 'application/wasm' } }))
    if (s.endsWith('/stdlib.zip')) return Promise.resolve(new Response(kit.zip))
    return self.realFetch(u, o)
  }
  const load = (extra) => loadPyodide({ indexURL: dir, stdLibURL: dir + 'stdlib.zip', stdout: (s) => console.log(s), stderr: (s) => console.log(s), ...extra })
  try { py = await load(kit.snap ? { _loadSnapshot: kit.snap } : { _makeSnapshot: true }) } finally { self.fetch = self.realFetch }
  for (const [name, src] of kit.app) {
    const path = '/srv/' + name
    py.FS.mkdirTree(path.slice(0, path.lastIndexOf('/')))
    py.FS.writeFile(path, src)
  }
  py.FS.mkdirTree('/data')
  if (kit.snap) return
  py.runPython('import sys; sys.path[:0] = ["/srv/web", "/srv"]; import bridge')
  try { kit.snap = py.makeMemorySnapshot() } catch (e) { console.log('无法生成启动快照', e) }
}

function bootLine(old) {
  if (old) py.FS.writeFile('/data/smartfactory.db', old)
  bridge = py.pyimport('bridge')
  const publish = (m) => { if (subscribed) outbox.push(m) }
  try { bridge.boot(publish) } catch (e) {
    if (!old) throw e
    py.FS.unlink('/data/smartfactory.db') // 保存的数据无法读取时重新开始
    bridge.boot(publish)
  }
}

async function start(base) {
  const dir = base + 'py/'
  self.realFetch = self.fetch.bind(self)
  store = await openStore()
  const read = async (key) => { try { return store && await io('readonly', (s) => s.get(key)) } catch { store = null } }
  const [manifest, kept, old] = await Promise.all([self.realFetch(dir + 'manifest.json', { cache: 'no-cache' }).then((r) => r.json()), read('kit'), read('db')])
  let kit = kept?.version === manifest.version ? kept : null
  if (kit) {
    try {
      post({ t: 'boot', text: '正在恢复仿真程序', ratio: 0.5, cached: true })
      await launchPython(dir, kit)
      bootLine(old)
    } catch (e) {
      console.log('本机保存的程序无法使用，重新下载', e)
      kit = bridge = null
    }
  }
  if (!kit) {
    const fresh = await fetchAll(dir, manifest.files)
    post({ t: 'boot', text: '正在启动仿真程序', ratio: 0.85, cached: false })
    await launchPython(dir, fresh)
    post({ t: 'boot', text: '正在初始化产线', ratio: 0.95, cached: false })
    bootLine(old)
    // 等画面稳定后再保存到本机，供下次直接恢复；空间不足时每次重新下载即可
    if (fresh.snap) setTimeout(() => { if (store) io('readwrite', (s) => s.put({ version: manifest.version, ...fresh }, 'kit')).catch((e) => console.log('程序未能保存到本机', e)) }, 4000)
  }
  setInterval(() => { if (++ticks % pause === 0) save() }, SAVE)
  post({ t: 'ready', saved: !!store })
  next = performance.now()
  loop()
}

// ---- 扫描定时 ----
function loop() {
  const now = performance.now()
  let n = Math.floor((now - next) / SCAN) + 1
  if (n > 12) { n = 1; next = now; bridge.overrun(++overrun) } // 页面在后台被暂停过：丢弃积压，不追赶
  if (n > 0) {
    next += n * SCAN
    bridge.cycle(n)
    flush()
  }
  timer = setTimeout(loop, Math.max(0, next - performance.now()))
}
function flush() { if (outbox.length) { post({ t: 'msg', data: outbox }); outbox = [] } }

self.onmessage = async ({ data: m }) => {
  if (m.t === 'start') {
    start(m.base).catch((e) => { clearTimeout(timer); console.log(e); post({ t: 'error', text: String(e?.message ?? e).trim().split('\n').pop() }) })
  } else if (m.t === 'request') {
    const r = JSON.parse(await bridge.request(m.method, m.url, m.body))
    post({ t: 'reply', id: m.id, ...r })
  } else if (m.t === 'subscribe') {
    subscribed = true
    post({ t: 'msg', data: bridge.hello().toJs() })
  } else if (m.t === 'save') save()
}
