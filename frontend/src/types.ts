export type Tag = { name: string; kind: 'DI' | 'DO' | 'AI' | 'AO'; addr: string; desc: string; device: string; unit: string; scale: number; index: number }
export type Vec2 = [number, number]

export interface Layout {
  PART_W: number; PART_H: number; BELT_Y: number; CONVEYORS: Record<string, Vec2>
  FEED_X: number; ST1_X: number; CNC_X: number; VIS_X: number; PICK_X: number; SENSORS: Record<string, number>
  ROBOT_X: number; ROBOT_Z: number; ROBOT: Record<'h0' | 'a1' | 'a2' | 'a3' | 'd4' | 'd6', number>; ROBOT_LIMITS: Vec2[]
  REWORK_X: number; SCRAP_X: number; NG_Z: number; NG_BOX_Y: number; NG_CAPACITY: number
  TOTE_Z: number; TOTE_Y: number; TOTE_L: number; TOTE_W: number; TOTE_H: number; TOTE_FLOOR: number; TOTE_SLOTS: Vec2[]
  TC: Record<string, Vec2>; TOTE_FEED_X: number; TOTE_LOAD_X: number; TOTE_IN_X: number; TOTE_STACK_MAX: number
  RACK_COLS: number; RACK_LEVELS: number; RACK_X0: number; RACK_PITCH_X: number; RACK_Y0: number; RACK_PITCH_Y: number
  AISLE_Z: number; RACK_Z: number; OUT_X: number; OUT_Z0: number; OUT_Z1: number; CRANE_FORK: number; MAGAZINE_MAX: number
}

export interface Config {
  layout: Layout; tags: Tag[]; products: { id: number; name: string; time: number; rpm: number }[]
  devices: { id: string; name: string }[]
  faults: { id: string; device: string; name: string; effect: string }[]
  steps: Record<string, string[]>; manual: { id: string; name: string }[]; speeds: number[]
}

export type PartRow = [id: number, product: number, x: number, y: number, z: number, machined: number]
export type ToteRow = [id: number, x: number, y: number, z: number, slots: number[]]

export interface Frame {
  t: 'frame'; ts: number; parts: PartRow[]; totes: ToteRow[]; rack: [col: number, level: number, product: number, qty: number][]
  held: [number, number] | null; robot: number[]; grip: number; crane: [number, number, number]
  belts: Record<string, number>; stops: Record<string, number>; feeder: number; mag: number; blank: number; stock: number; disp: number
  cnc: { door: number; clamp: number; z: number; rpm: number; cut: boolean; p: number }
  cam: boolean; boxes: [number[], number[]]; door: boolean
}

export type DevState = 'run' | 'idle' | 'warn' | 'fault'
export interface Alarm { code: string; level: 'fault' | 'warn'; device: string; text: string; hint: string; raised: number; acked: boolean; cond: boolean }
export interface Order {
  id: number; no: string; product: number; qty: number; priority: number; note: string; status: 'waiting' | 'active' | 'paused' | 'done' | 'cancelled'
  closing: number; released: number; good: number; rework: number; scrap: number; created: number; started: number | null; finished: number | null
}
export interface Kpi {
  total: number; ok: number; rework: number; scrap: number; stored: number; shipped: number; yield_: number | null; yield_recent: number | null
  takt: number | null; takt_last: number | null; uph: number | null; oee: { a: number | null; p: number | null; q: number | null; oee: number | null }
  run_time: number; fault_time: number; idle_time: number; energy: number; since: number
}
/** limit：当前步的监视时间（秒），0 表示不监视；conds：转移条件及是否满足 */
export interface Station { name: string; title: string; step: number; text: string; t: number; limit: number; conds: [string, number][] }
export interface PlcMonitor { start: [string, number][]; timers: [name: string, et: number, pt: number][]; counters: [name: string, cv: number, pv: number][] }
export type LineState = 'stopped' | 'resetting' | 'idle' | 'run' | 'stopping' | 'fault' | 'estop'
export interface Status {
  t: 'status'; now: number; state: LineState; state_text: string; mode: 'auto' | 'manual'; homed: boolean; track_lost: boolean; estop: boolean
  kpi: Kpi; wip: number; order: Order | null; stations: Station[]; plc: PlcMonitor
  devices: Record<string, [DevState, string]>; alarms: Alarm[]; di: number[]; do: number[]; ai: number[]; ao: number[]
  force: Record<string, boolean | number>; faults: string[]; manual: { switches: Record<string, boolean>; task: string | null; jog: number }
  twin: {
    wear: number; tool: number; cnc_cycle: number; progress: number; tcp: number[]; rob_speed: number; crane_v: number
    hours: Record<string, number>; speeds: Record<string, number>; boxes: Vec2; compressor: boolean; energy: number; tote: number
  }
  sys: {
    scan_ms: number; scan_us: number; scan_us_max: number; scans: number; speed: number; overruns: number
    driver: { name: string; title: string; external: boolean; connected: boolean; detail: string; cycle_ms?: number }
  }
}
export interface RackItem { col: number; level: number; product: number; qty: number; time: number; order: string; sns: number[] }
export interface Param { key: string; group: string; label: string; value: number; default: number; min: number; max: number; step: number; unit: string; desc: string }
export interface MaintItem {
  id: string; device: string; device_name: string; text: string; basis: string; unit: string; used: number; total: number
  interval: number; last: number | null; ratio: number; state: 'ok' | 'soon' | 'due'; hours_left: number | null
}
export interface Trace {
  sn: number; order_no: string; product: number; result: 'OK' | 'RW' | 'SC'; dev: number; place: string; seconds: number; finished: boolean
  steps: { t: number; device: string; device_name: string; text: string; info: string[] }[]
  alarms: { code: string; level: string; device_name: string; text: string; raised: number; cleared: number | null }[]
}
export interface LogRow { ts: number; kind: string; text: string }
