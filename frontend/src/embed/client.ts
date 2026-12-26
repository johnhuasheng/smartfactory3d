/** 网页在线版的页面侧：启动仿真线程（Web Worker），转发请求与实时数据。 */
import { reactive } from 'vue'
import type { Listener, Reply } from '../transport'

export const boot = reactive({ text: '正在准备…', ratio: 0, error: '', saved: true, cached: false })

type In = { t: 'boot'; text: string; ratio: number; cached: boolean } | { t: 'ready'; saved: boolean } | { t: 'error'; text: string } | { t: 'msg'; data: string[] } | { t: 'reply'; id: number; status: number; body: any }
let worker: Worker | null = null
let seq = 0
let ready: Promise<void> | null = null
let listener: Listener | null = null
const waiting = new Map<number, (r: Reply) => void>()

function launch(): Promise<void> {
  return new Promise((resolve, reject) => {
    let alive = false
    const attach = (w: Worker, retry?: () => Worker) => {
      worker = w
      w.onmessage = (e: MessageEvent<In>) => {
        const m = e.data
        alive = true
        if (m.t === 'boot') Object.assign(boot, { text: m.text, ratio: m.ratio, cached: m.cached })
        else if (m.t === 'ready') { boot.saved = m.saved; resolve() }
        else if (m.t === 'error') { boot.error = m.text; reject(new Error(m.text)) }
        else if (m.t === 'msg') for (const s of m.data) listener?.message(JSON.parse(s))
        else if (m.t === 'reply') { waiting.get(m.id)?.(m); waiting.delete(m.id) }
      }
      w.onerror = (e) => {
        if (alive) return
        if (retry) attach(retry())
        else { boot.error = `浏览器无法启动仿真线程${e.message ? '：' + e.message : ''}`; reject(new Error(boot.error)) }
      }
      w.postMessage({ t: 'start', base: new URL('.', document.baseURI).href })
    }
    // 页面处于受限框架时，浏览器可能拒绝直接加载脚本线程，改由 blob 引导
    const viaBlob = () => new Worker(URL.createObjectURL(new Blob([`import ${JSON.stringify(new URL('py/worker.js', document.baseURI).href)}`], { type: 'text/javascript' })), { type: 'module' })
    try {
      attach(new Worker(new URL('py/worker.js', document.baseURI), { type: 'module' }), viaBlob)
    } catch {
      attach(viaBlob())
    }
  })
}

export async function request(method: string, url: string, body?: unknown): Promise<Reply> {
  await (ready ??= launch())
  return new Promise((resolve) => {
    waiting.set(++seq, resolve)
    worker!.postMessage({ t: 'request', id: seq, method, url: '/api' + url, body: body === undefined ? null : JSON.stringify(body) })
  })
}

export function connect(on: Listener) {
  listener = on
  on.open()
  worker!.postMessage({ t: 'subscribe' })
  // 切到后台或关闭页面前保存一次，下次打开时接着运行
  document.addEventListener('visibilitychange', () => { if (document.hidden) worker!.postMessage({ t: 'save' }) })
  addEventListener('pagehide', () => worker!.postMessage({ t: 'save' }))
}

/** 清除保存在本机浏览器中的数据，重新开始 */
export function wipe() {
  worker?.terminate()
  const q = indexedDB.deleteDatabase('smartfactory')
  q.onsuccess = q.onerror = q.onblocked = () => location.reload()
}
