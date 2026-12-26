import { computed, reactive, ref, shallowRef } from 'vue'
import { get } from './api'
import { connect, EMBED, preset } from './transport'
import type { Config, DevState, Frame, LogRow, MaintItem, Order, Param, RackItem, Status, Tag } from './types'

export const config = shallowRef<Config | null>(null)
/** 在线版随页附带的设备初始姿态，仿真启动前用于摆放三维模型 */
export const firstFrame = shallowRef<Frame | null>(null)
export const status = shallowRef<Status | null>(null)
export const orders = shallowRef<Order[]>([])
export const params = shallowRef<Param[]>([])
export const warehouse = shallowRef<{ rack: RackItem[]; requests: [number, number][] }>({ rack: [], requests: [] })
export const logs = shallowRef<LogRow[]>([])
export const maint = shallowRef<MaintItem[]>([])
export const online = ref(false)
export const selected = ref<string | null>(null)
/** dock：数据面板的当前页签；page：手机布局的当前页面；sn：质量追溯页正在查看的序列号 */
export const ui = reactive({ dock: 'trend', dockOpen: true, page: 'kpi' as 'kpi' | 'device' | 'fault' | 'data', sn: null as number | null })
export function openDock(id: string) { ui.dock = id; ui.dockOpen = true; ui.page = 'data' }
export function openTrace(sn: number) { ui.sn = sn; openDock('quality') }

// ---- 手机布局：窄屏，或横放的手机 ----
const narrow = matchMedia('(max-width: 760px), (max-height: 500px) and (pointer: coarse)')
export const mobile = ref(narrow.matches)
narrow.addEventListener('change', (e) => { mobile.value = e.matches })

/** 本机偏好；浏览器禁止存储时返回空 */
export const prefs = {
  get(k: string) { try { return localStorage.getItem(k) } catch { return null } },
  set(k: string, v: string) { try { localStorage.setItem(k, v) } catch { /* 仅本次有效 */ } },
}

const frameListeners = new Set<(f: Frame) => void>()
export const onFrame = (fn: (f: Frame) => void) => { frameListeners.add(fn); return () => frameListeners.delete(fn) }

// ---- I/O 索引 ----
const KEY = { DI: 'di', DO: 'do', AI: 'ai', AO: 'ao' } as const
export const tagsBy = computed(() => {
  const g: Record<Tag['kind'], Tag[]> = { DI: [], DO: [], AI: [], AO: [] }
  for (const t of config.value?.tags ?? []) g[t.kind].push(t)
  return g
})
const position = computed(() => {
  const m = new Map<string, number>()
  for (const list of Object.values(tagsBy.value)) list.forEach((t, i) => m.set(`${t.kind}:${t.name}`, i))
  return m
})
export const rawOf = (kind: Tag['kind'], name: string) => status.value?.[KEY[kind]][position.value.get(`${kind}:${name}`) ?? -1] ?? 0
export const bit = (kind: 'DI' | 'DO', name: string) => !!rawOf(kind, name)
const scales = computed(() => new Map((config.value?.tags ?? []).map((t) => [`${t.kind}:${t.name}`, t.scale])))
export const analog = (kind: 'AI' | 'AO', name: string) => rawOf(kind, name) * (scales.value.get(`${kind}:${name}`) ?? 1)

export const productName = (id: number) => config.value?.products.find((p) => p.id === id)?.name ?? '—'
export const deviceName = (id: string) => config.value?.devices.find((d) => d.id === id)?.name ?? id
export const devState = (id: string): [DevState, string] => status.value?.devices[id] ?? ['idle', '—']

// ---- 时间与数值格式 ----
const p2 = (n: number) => String(n).padStart(2, '0')
export const clock = (ts: number | null | undefined) => {
  if (!ts) return '—'
  const d = new Date(ts * 1000)
  return `${p2(d.getHours())}:${p2(d.getMinutes())}:${p2(d.getSeconds())}`
}
export const dateTime = (ts: number | null | undefined) => {
  if (!ts) return '—'
  const d = new Date(ts * 1000)
  return `${p2(d.getMonth() + 1)}-${p2(d.getDate())} ${clock(ts)}`
}
export const duration = (s: number) => `${p2(Math.floor(s / 3600))}:${p2(Math.floor(s / 60) % 60)}:${p2(Math.floor(s % 60))}`
export const pct = (v: number | null | undefined, n = 1) => (v == null ? '—' : (v * 100).toFixed(n))
export const num = (v: number | null | undefined, n = 1) => (v == null ? '—' : v.toFixed(n))

// ---- 实时数据通道 ----
let opened = false
const loadLogs = async () => { logs.value = await get<LogRow[]>('/logs?limit=100') }

function onMessage(m: any) {
  if (m.t === 'frame') for (const fn of frameListeners) fn(m)
  else if (m.t === 'status') status.value = m
  else if (m.t === 'orders') orders.value = m.orders
  else if (m.t === 'warehouse') warehouse.value = m
  else if (m.t === 'params') params.value = m.params
  else if (m.t === 'maint') maint.value = m.items
  else if (m.t === 'logs') logs.value = [...m.logs.slice().reverse(), ...logs.value].slice(0, 200)
}

export async function init() {
  // 在线版：先用随页附带的产线配置显示三维厂房，仿真程序在后台线程加载
  if (EMBED) preset().then((p) => { if (p && !config.value) { firstFrame.value = p.frame; config.value = p.config } })
  for (;;) {
    try {
      const c = await get<Config>('/config')
      config.value ??= c
      await loadLogs()
      break
    } catch {
      if (EMBED) return           // 在线版启动失败时页面显示原因
      await new Promise((r) => setTimeout(r, 1500))
    }
  }
  connect({
    open() {
      online.value = true
      if (opened) loadLogs().catch(() => {})      // 重连后补齐断线期间的日志
      opened = true
    },
    message: onMessage,
    close() { online.value = false },
  })
}
