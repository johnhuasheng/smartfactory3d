import * as THREE from 'three'
import type { Layout } from '../types'
import { Batch, InstancePool, mergeColored } from './builder'
import { beltTexture, textTexture, type Materials } from './materials'

export interface Device { group: THREE.Group; label: THREE.Vector3 }
const device = (id: string, label: [number, number, number]): Device => {
  const group = new THREE.Group()
  group.userData.device = id
  return { group, label: new THREE.Vector3(...label) }
}

/** 设备上的显示屏：标题与若干行实时数据，内容变化时才重绘 */
export class Screen {
  readonly mesh: THREE.Mesh
  private tex: THREE.CanvasTexture
  private ctx: CanvasRenderingContext2D
  private last = ''
  constructor(w: number, h: number) {
    const c = document.createElement('canvas')
    c.width = 256
    c.height = Math.round((256 * h) / w)
    this.ctx = c.getContext('2d')!
    this.tex = new THREE.CanvasTexture(c)
    this.tex.colorSpace = THREE.SRGBColorSpace
    this.mesh = new THREE.Mesh(new THREE.PlaneGeometry(w, h),
      new THREE.MeshStandardMaterial({ color: 0x000000, emissive: 0xffffff, emissiveMap: this.tex, emissiveIntensity: 0.9, roughness: 0.3 }))
  }
  show(lines: string[]) {
    const key = lines.join('|')
    if (key === this.last) return
    this.last = key
    const g = this.ctx, H = g.canvas.height, step = (H - 38) / Math.max(1, lines.length - 1)
    g.fillStyle = '#0f1c1f'; g.fillRect(0, 0, 256, H)
    g.fillStyle = '#1f8278'; g.fillRect(0, 0, 256, 30)
    g.fillStyle = '#e8f1ef'; g.font = '600 19px "Microsoft YaHei","WenQuanYi Zen Hei",sans-serif'
    g.fillText(lines[0], 10, 22)
    g.font = '20px "Microsoft YaHei","WenQuanYi Zen Hei",sans-serif'
    lines.slice(1).forEach((s, i) => g.fillText(s, 10, 34 + step * (i + 0.72)))
    this.tex.needsUpdate = true
  }
}

/** 光电传感器：发射端与反射板，指示灯随信号变化 */
export class Sensor {
  led = new THREE.MeshStandardMaterial({ color: 0x20302a, emissive: 0x37d08a, emissiveIntensity: 0 })
  constructor(parent: THREE.Group, m: Materials, x: number, y: number, z: number, along: 'x' | 'z' = 'z') {
    const b = new Batch()
    const off = (d: number): [number, number, number] => (along === 'z' ? [x, y, z + d] : [x + d, y, z])
    const [ax, ay, az] = off(0.37), [bx, by, bz] = off(-0.37)
    b.rbox(m.black, 0.045, 0.07, 0.05, ax, ay, az, 0.006).box(m.steel, 0.02, 0.22, 0.02, ax, ay - 0.13, az + 0.02)
    b.box(m.yellow, along === 'z' ? 0.06 : 0.012, 0.06, along === 'z' ? 0.012 : 0.06, bx, by, bz).box(m.steel, 0.02, 0.22, 0.02, bx, by - 0.13, bz - 0.02)
    parent.add(b.build())
    const led = new THREE.Mesh(new THREE.SphereGeometry(0.014, 10, 8), this.led)
    led.position.set(ax, ay + 0.04, az)
    parent.add(led)
  }
  set(on: boolean) { this.led.emissiveIntensity = on ? 2.4 : 0 }
}

/** 挡停气缸：放行时下降 */
export class Stopper {
  private pin = new THREE.Group()
  constructor(parent: THREE.Group, m: Materials, x: number, private y: number, z: number, span: number) {
    const b = new Batch()
    b.rbox(m.steel, 0.025, 0.09, span, 0, 0, 0, 0.006).cyl(m.chrome, 0.014, 0.2, 0, -0.12, 0)
    this.pin.add(b.build())
    this.pin.position.set(x, y, z)
    parent.add(this.pin)
  }
  set(v: number) { this.pin.position.y = this.y - v * 0.13 }
}

/** 皮带输送机 */
export class BeltConveyor {
  dev: Device
  private tex: THREE.Texture
  constructor(id: string, m: Materials, L: Layout, range: [number, number]) {
    const [a, b] = range, len = b - a, cx = (a + b) / 2, y = L.BELT_Y, W = 0.56
    this.dev = device(id, [cx, y + 0.42, 0.45])
    const t = new Batch()
    for (const s of [-1, 1]) {
      t.rbox(m.aluminium, len - 0.03, 0.14, 0.045, cx, y - 0.075, s * (W / 2 + 0.03), 0.008)
      t.box(m.dark, len - 0.03, 0.022, 0.012, cx, y - 0.075, s * (W / 2 + 0.056))
      t.cyl(m.steel, 0.011, len - 0.1, cx, y + 0.075, s * (W / 2 + 0.02), 'x', 0.011, 8)            // 导向条
      for (let x = a + 0.3; x < b - 0.1; x += 0.9) t.box(m.steel, 0.02, 0.11, 0.02, x, y + 0.03, s * (W / 2 + 0.045))
    }
    const legs = Math.max(2, Math.round(len / 1.4))
    for (let i = 0; i < legs; i++) {
      const x = a + 0.25 + ((len - 0.5) * i) / (legs - 1)
      for (const s of [-1, 1]) t.box(m.aluminium, 0.06, y - 0.16, 0.06, x, (y - 0.12) / 2, s * (W / 2)).cyl(m.black, 0.045, 0.03, x, 0.015, s * (W / 2))
      t.box(m.aluminium, 0.045, 0.045, W, x, 0.24, 0)
    }
    for (const s of [-1, 1]) t.box(m.aluminium, len - 0.5, 0.04, 0.04, cx, 0.24, (s * W) / 2)
    for (const x of [a + 0.05, b - 0.05]) t.cyl(m.steel, 0.046, W + 0.03, x, y - 0.05, 0, 'z')
    // 减速电机
    const mx = b - 0.32
    t.rbox(m.teal, 0.16, 0.16, 0.13, mx, y - 0.24, W / 2 + 0.06, 0.02).cyl(m.dark, 0.068, 0.24, mx, y - 0.24, W / 2 + 0.24, 'z')
    for (let i = 0; i < 5; i++) t.cyl(m.grey, 0.076, 0.012, mx, y - 0.24, W / 2 + 0.16 + i * 0.036, 'z')
    t.box(m.grey, 0.09, 0.06, 0.1, mx, y - 0.14, W / 2 + 0.22)
    this.dev.group.add(t.build())

    this.tex = beltTexture(len / 1.6)
    const mat = new THREE.MeshStandardMaterial({ map: this.tex, roughness: 0.88 })
    const belt = new THREE.Mesh(new THREE.PlaneGeometry(W, len - 0.06), mat)
    belt.rotation.set(-Math.PI / 2, 0, -Math.PI / 2)
    belt.position.set(cx, y, 0)
    belt.receiveShadow = true
    const under = new THREE.Mesh(new THREE.BoxGeometry(len - 0.08, 0.09, W - 0.01), m.rubber)
    under.position.set(cx, y - 0.052, 0)
    this.dev.group.add(belt, under)
  }
  set(travel: number) { this.tex.offset.y = -(travel / 1.6) % 1 }
}

/** 辊道输送机（料箱线、出库线） */
export function rollerConveyor(m: Materials, along: 'x' | 'z', from: number, to: number, cross: number, y: number, width = 0.74) {
  const b = new Batch(), len = to - from, c = (from + to) / 2
  const at = (u: number, v: number, yy: number): [number, number, number] => (along === 'x' ? [u, yy, cross + v] : [cross + v, yy, u])
  const box = (mat: THREE.Material, lu: number, h: number, lv: number, u: number, v: number, yy: number) => {
    const [x, py, z] = at(u, v, yy)
    b.box(mat, along === 'x' ? lu : lv, h, along === 'x' ? lv : lu, x, py, z)
  }
  for (const s of [-1, 1]) {
    box(m.aluminium, len, 0.13, 0.04, c, s * (width / 2 + 0.02), y - 0.05)
    box(m.teal, len, 0.025, 0.044, c, s * (width / 2 + 0.02), y - 0.05)
  }
  const n = Math.round(len / 0.115)
  for (let i = 0; i < n; i++) {
    const [x, py, z] = at(from + (i + 0.5) * (len / n), 0, y - 0.026)
    b.cyl(m.steel, 0.026, width, x, py, z, along === 'x' ? 'z' : 'x', 0.026, 12)
  }
  const legs = Math.max(2, Math.round(len / 1.4) + 1)
  for (let i = 0; i < legs; i++) {
    const u = from + 0.15 + ((len - 0.3) * i) / (legs - 1)
    for (const s of [-1, 1]) box(m.aluminium, 0.05, y - 0.11, 0.05, u, s * (width / 2), (y - 0.11) / 2)
    box(m.aluminium, 0.04, 0.04, width, u, 0, 0.2)
  }
  const [mx, my, mz] = at(to - 0.5, width / 2 + 0.12, y - 0.2)
  b.rbox(m.dark, 0.16, 0.14, 0.16, mx, my, mz, 0.02)
  return b.build()
}

/** 上料机：料仓、推料气缸 */
export class FeederModel {
  dev: Device
  private ram = new THREE.Group()
  private stack: InstancePool
  constructor(m: Materials, private L: Layout, private raw: THREE.BufferGeometry[]) {
    const x = L.FEED_X, y = L.BELT_Y, z = -0.72
    this.dev = device('feeder', [x, 2.75, z])
    const b = new Batch()
    b.rbox(m.white, 0.62, 0.72, 1.0, x, 0.4, -0.95, 0.02).box(m.dark, 0.64, 0.06, 1.02, x, 0.03, -0.95).box(m.steel, 0.42, 0.03, 0.85, x, y - 0.018, -0.72)
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) b.box(m.aluminium, 0.035, 1.75, 0.035, x + sx * 0.165, y + 0.93, z + sz * 0.165)
    for (const yy of [y + 0.55, y + 1.15, y + 1.78]) for (const s of [-1, 1])
      b.box(m.aluminium, 0.36, 0.03, 0.025, x, yy, z + s * 0.17).box(m.aluminium, 0.025, 0.03, 0.36, x + s * 0.17, yy, z)
    b.cyl(m.aluminium, 0.055, 0.5, x, y + 0.07, -1.32, 'z').rbox(m.dark, 0.15, 0.15, 0.05, x, y + 0.07, -1.07, 0.01).rbox(m.dark, 0.15, 0.15, 0.05, x, y + 0.07, -1.57, 0.01)
    b.pipe(m.copper, 0.008, [[x + 0.07, y + 0.12, -1.1], [x + 0.2, y + 0.2, -1.25], [x + 0.25, y - 0.1, -1.3]])
    b.box(m.teal, 0.63, 0.05, 1.01, x, 0.62, -0.95)
    this.dev.group.add(b.build())
    const r = new Batch()
    r.cyl(m.chrome, 0.018, 0.75, 0, 0, -0.39, 'z').rbox(m.steel, 0.2, 0.1, 0.03, 0, 0, 0, 0.006)
    this.ram.add(r.build())
    this.ram.position.set(x, y + 0.07, z - 0.16)
    this.dev.group.add(this.ram)
    this.stack = new InstancePool(raw[0], m.partRaw, 12)
    this.dev.group.add(this.stack.mesh)
  }
  set(pos: number, count: number, blank: number) {
    this.stack.mesh.geometry = this.raw[blank - 1] ?? this.raw[0]
    const { FEED_X: x, BELT_Y: y, PART_H: h } = this.L
    this.ram.position.z = -0.88 + 0.72 * pos
    const lift = Math.min(1, pos * 5) * h
    this.stack.begin()
    for (let i = 0; i < Math.min(count, 12); i++) this.stack.put(x, y + lift + i * h, -0.72)
    this.stack.end()
  }
}

/** 加工中心 */
export class CncModel {
  dev: Device
  private head = new THREE.Group()
  private tool = new THREE.Group()
  private jaws: THREE.Object3D[] = []
  private doors: THREE.Object3D[] = []
  private coolant: THREE.Mesh
  private inner = new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0xeaf4ff, emissiveIntensity: 0.6 })
  private screen = new Screen(0.38, 0.26)
  constructor(m: Materials, L: Layout) {
    const X = L.CNC_X, y = L.BELT_Y, W = 2.3, D = 1.9, z0 = -0.15
    this.dev = device('cnc', [X, 2.85, 0])
    const b = new Batch()
    // 底座与机身
    for (const s of [-1, 1]) b.rbox(m.white, W, 0.62, 0.5, X, 0.41, z0 + s * (D / 2 - 0.25), 0.02)
    b.box(m.dark, W + 0.02, 0.1, D + 0.02, X, 0.05, z0)
    b.rbox(m.white, W, 0.5, D, X, 2.2, z0, 0.04)
    b.rbox(m.white, W, 1.3, 0.1, X, 1.35, z0 - D / 2 + 0.05, 0.02)
    b.box(m.teal, W + 0.012, 0.09, D + 0.012, X, 2.02, z0)
    // 前面板：左侧整板、右侧观察窗
    const zf = z0 + D / 2 - 0.04
    b.rbox(m.white, 0.34, 1.32, 0.08, X - W / 2 + 0.17, 1.35, zf, 0.01).rbox(m.white, 0.24, 1.32, 0.08, X + W / 2 - 0.12, 1.35, zf, 0.01)
    b.box(m.white, W, 0.13, 0.08, X, 0.77, zf).box(m.dark, W - 0.58, 0.03, 0.09, X - (-0.05), 0.85, zf).box(m.dark, W - 0.58, 0.03, 0.09, X + 0.05, 1.96, zf)
    b.box(m.dark, 0.03, 1.12, 0.09, X - W / 2 + 0.35, 1.4, zf).box(m.dark, 0.03, 1.12, 0.09, X + W / 2 - 0.25, 1.4, zf).box(m.dark, 0.035, 1.12, 0.1, X + 0.05, 1.4, zf)
    b.cyl(m.steel, 0.014, 0.42, X + 0.13, 1.35, zf + 0.09)
    // 面板拼缝、检修门与散热格栅
    const zp = z0 + D / 2 + 0.001
    for (const dx of [-0.38, 0.38]) b.box(m.dark, 0.006, 0.6, 0.006, X + dx, 0.41, zp)
    for (let k = 0; k < 6; k++) b.box(m.dark, 0.44, 0.012, 0.006, X - 0.76, 0.26 + k * 0.034, zp)
    b.box(m.black, 0.03, 0.1, 0.02, X + 0.3, 0.45, zp).box(m.black, 0.03, 0.1, 0.02, X + 0.46, 0.45, zp).box(m.dark, W - 0.1, 0.006, 0.006, X, 2.12, zp)
    // 两侧通道口立柱
    for (const s of [-1, 1]) {
      const xs = X + s * (W / 2 - 0.03)
      b.box(m.white, 0.06, 1.3, 0.42, xs, 1.35, z0 + D / 2 - 0.25).box(m.white, 0.06, 1.3, 0.36, xs, 1.35, z0 - D / 2 + 0.23)
      b.box(m.white, 0.06, 0.42, 1.2, xs, 1.76, z0 + 0.0)
    }
    // 操作按钮、检修门把手、顶部吊环与底部调平脚
    for (let i = 0; i < 6; i++) b.cyl([m.grey, m.grey, m.teal, m.grey, m.yellow, m.red][i], i === 5 ? 0.024 : 0.013, 0.025, X + W / 2 - 0.28 + i * 0.062, 1.37 - (i === 5 ? 0.02 : 0), zf + 0.435, 'z')
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) {
      b.cyl(m.steel, 0.022, 0.05, X + sx * (W / 2 - 0.2), 2.47, z0 + sz * (D / 2 - 0.2)).box(m.dark, 0.16, 0.03, 0.16, X + sx * (W / 2 + 0.03), 0.015, z0 + sz * (D / 2 - 0.2))
    }
    // 右侧气源处理单元与冷却液管
    b.rbox(m.grey, 0.06, 0.2, 0.3, X + W / 2 + 0.03, 0.42, 0.42, 0.01)
    for (let i = 0; i < 3; i++) b.cyl(i ? m.grey : m.teal, 0.028, 0.13, X + W / 2 + 0.09, 0.4, 0.33 + i * 0.085)
    b.pipe(m.black, 0.012, [[X + W / 2 + 0.09, 0.32, 0.33], [X + W / 2 + 0.12, 0.12, 0.2], [X + W / 2 + 0.1, 0.03, -0.3], [X + W / 2 + 0.1, 0.03, -1.0]])
    // 内部床身、立柱
    b.box(m.grey, W - 0.2, 0.05, D - 0.25, X, 0.7, z0).rbox(m.dark, 0.6, 1.1, 0.22, X, 1.42, -0.86, 0.02)
    for (const s of [-1, 1]) b.box(m.steel, 0.045, 1.05, 0.05, X + s * 0.2, 1.42, -0.73)
    // 顶部油雾收集器与管线
    b.cyl(m.grey, 0.17, 0.42, X - 0.6, 2.66, -0.45).cyl(m.dark, 0.18, 0.05, X - 0.6, 2.86, -0.45).rbox(m.grey, 0.5, 0.2, 0.4, X + 0.5, 2.54, -0.4, 0.02)
    b.pipe(m.dark, 0.04, [[X - 0.6, 2.85, -0.45], [X - 0.6, 3.05, -0.6], [X - 0.6, 3.05, -2.3], [X - 0.6, 3.05, -2.6]])
    // 操作面板悬臂
    b.cyl(m.grey, 0.03, 0.34, X + W / 2 - 0.12, 2.0, zf + 0.2, 'z').cyl(m.grey, 0.03, 0.28, X + W / 2 - 0.12, 1.86, zf + 0.36)
    b.rbox(m.dark, 0.46, 0.62, 0.09, X + W / 2 - 0.12, 1.5, zf + 0.38, 0.02, [-0.12, 0, 0])
    this.dev.group.add(b.build())

    const scr = this.screen.mesh
    scr.position.set(X + W / 2 - 0.12, 1.62, zf + 0.412)
    scr.rotation.x = -0.12
    this.dev.group.add(scr)

    const plate = new THREE.Mesh(new THREE.PlaneGeometry(0.62, 0.12), new THREE.MeshStandardMaterial({ map: textTexture(['VMC 850 立式加工中心'], 512, 100, '#d6dad9', '#22383a', 42), roughness: 0.5 }))
    plate.position.set(X - 0.72, 2.28, z0 + D / 2 + 0.004)
    this.dev.group.add(plate)
    const warn = new THREE.Mesh(new THREE.PlaneGeometry(0.3, 0.11), new THREE.MeshStandardMaterial({ map: textTexture(['注意 运动部件'], 256, 94, '#d9ad26', '#1b1c1d', 34), roughness: 0.55 }))
    warn.position.set(X - W / 2 + 0.17, 1.78, zf + 0.0415)
    this.dev.group.add(warn)
    const glass = new THREE.Mesh(new THREE.PlaneGeometry(W - 0.6, 1.1), m.glass)
    glass.position.set(X + 0.05, 1.4, zf)
    const light = new THREE.Mesh(new THREE.BoxGeometry(1.5, 0.03, 0.08), this.inner)
    light.position.set(X, 1.93, 0.42)
    this.dev.group.add(glass, light)

    const h = new Batch()
    h.rbox(m.white, 0.42, 0.5, 0.5, 0, 0.42, -0.42, 0.03).cyl(m.steel, 0.12, 0.34, 0, 0.3, 0).cyl(m.dark, 0.085, 0.09, 0, 0.1, 0).rbox(m.dark, 0.26, 0.24, 0.24, 0, 0.55, 0, 0.02)
    this.head.add(h.build())
    const t = new Batch()
    t.cyl(m.chrome, 0.045, 0.07, 0, 0.03, 0).cyl(m.chrome, 0.026, 0.12, 0, -0.05, 0)
    for (let i = 0; i < 3; i++) t.box(m.steel, 0.075, 0.05, 0.012, 0, -0.1, 0, [0, (i * Math.PI) / 3, 0])
    this.tool.add(t.build())
    this.head.add(this.tool)
    this.head.position.set(X, 1.42, 0)
    this.dev.group.add(this.head)

    for (const s of [-1, 1]) {
      const j = new Batch()
      j.rbox(m.steel, 0.22, 0.09, 0.07, 0, 0, s * 0.035, 0.006).box(m.dark, 0.14, 0.06, 0.12, 0, -0.01, s * 0.13)
      const o = j.build()
      o.position.set(X, y + 0.06, s * 0.22)
      this.jaws.push(o)
      this.dev.group.add(o)
      const dr = new THREE.Mesh(new THREE.BoxGeometry(0.03, 0.66, 0.92), m.grey)
      dr.castShadow = true
      dr.position.set(X + s * (W / 2 - 0.03), 1.2, z0 + 0.12)
      this.doors.push(dr)
      this.dev.group.add(dr)
    }
    this.coolant = new THREE.Mesh(new THREE.CylinderGeometry(0.008, 0.014, 0.3, 8), new THREE.MeshPhysicalMaterial({ color: 0xcfe6e4, transparent: true, opacity: 0.45, roughness: 0.1 }))
    this.coolant.position.set(0.09, -0.02, 0.05)
    this.coolant.rotation.z = -0.45
    this.head.add(this.coolant)
  }
  set(door: number, clamp: number, z: number, cut: boolean) {
    for (const d of this.doors) d.position.y = 1.2 + (1 - door) * 0.62
    this.jaws.forEach((j, i) => { j.position.z = (i ? 1 : -1) * (0.235 - 0.1 * clamp) })
    this.head.position.y = 1.62 - 0.46 * z
    this.coolant.visible = cut
    this.inner.emissiveIntensity = door > 0.5 ? 2.2 : 0.7
  }
  spin(da: number) { this.tool.rotation.y += da }
  display(lines: string[]) { this.screen.show(lines) }
}

/** 视觉检测站 */
export class VisionModel {
  dev: Device
  private ring = new THREE.MeshStandardMaterial({ color: 0xe8ecec, emissive: 0xffffff, emissiveIntensity: 0 })
  private line: THREE.Mesh
  readonly screen = new Screen(0.24, 0.165)
  constructor(m: Materials, L: Layout) {
    const X = L.VIS_X, y = L.BELT_Y
    this.dev = device('vision', [X, 2.4, 0])
    const b = new Batch()
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) b.box(m.aluminium, 0.06, 2.0, 0.06, X + sx * 0.42, 1.0, sz * 0.46).box(m.dark, 0.13, 0.015, 0.13, X + sx * 0.42, 0.01, sz * 0.46)
    for (const sz of [-1, 1]) b.box(m.aluminium, 0.9, 0.06, 0.06, X, 2.0, sz * 0.46).box(m.aluminium, 0.9, 0.06, 0.06, X, 0.4, sz * 0.46)
    for (const sx of [-1, 1]) b.box(m.aluminium, 0.06, 0.06, 0.92, X + sx * 0.42, 2.0, 0)
    b.rbox(m.dark, 0.86, 0.34, 0.9, X, 1.83, 0, 0.02).box(m.teal, 0.868, 0.04, 0.908, X, 1.69, 0)
    b.rbox(m.black, 0.12, 0.2, 0.12, X, 1.6, 0, 0.01).cyl(m.dark, 0.045, 0.14, X, 1.46, 0).cyl(m.chrome, 0.047, 0.014, X, 1.4, 0)
    b.rbox(m.white, 0.3, 0.42, 0.16, X + 0.42, 1.25, 0.56, 0.015).box(m.black, 0.26, 0.19, 0.01, X + 0.42, 1.34, 0.642)
    this.dev.group.add(b.build())
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.14, 0.022, 10, 36), this.ring)
    ring.rotation.x = Math.PI / 2
    ring.position.set(X, 1.38, 0)
    this.line = new THREE.Mesh(new THREE.BoxGeometry(0.006, 0.002, 0.44), new THREE.MeshBasicMaterial({ color: 0xff5a4a }))
    this.line.position.set(X, y + L.PART_H + 0.004, 0)
    this.screen.mesh.position.set(X + 0.42, 1.34, 0.648)
    this.dev.group.add(ring, this.line, this.screen.mesh)
  }
  set(light: boolean, scanning: boolean, time: number, x: number) {
    this.ring.emissiveIntensity = light ? 2.6 : 0.05
    this.line.visible = scanning
    this.line.position.x = x + Math.sin(time * 6) * 0.12
  }
}

/** 塔灯 */
export class AndonLight {
  private mats: THREE.MeshStandardMaterial[]
  constructor(parent: THREE.Object3D, m: Materials, x: number, y: number, z: number) {
    const b = new Batch()
    b.cyl(m.steel, 0.014, 0.3, x, y + 0.15, z).cyl(m.dark, 0.05, 0.03, x, y + 0.3, z).cyl(m.dark, 0.05, 0.03, x, y + 0.61, z)
    parent.add(b.build())
    this.mats = [0xc43a2c, 0xd9a02a, 0x2f9e5c].map((c, i) => {
      const mat = new THREE.MeshStandardMaterial({ color: c, emissive: c, emissiveIntensity: 0, roughness: 0.35 })
      const o = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.045, 0.088, 20), mat)
      o.position.set(x, y + 0.55 - i * 0.094, z)
      parent.add(o)
      return mat
    })
  }
  set(r: boolean, yl: boolean, g: boolean) {
    ;[r, yl, g].forEach((v, i) => { this.mats[i].emissiveIntensity = v ? 2.2 : 0.04 })
  }
}

// ---------------- 工件与料箱几何 ----------------
const RAW = 0x6d655c, FIN = 0xc9ced0, BORE = 0x2c3032, EDGE = 0x9fa6a9
const cylG = (r: number, h: number, seg = 32) => new THREE.CylinderGeometry(r, r, h, seg)

export function partGeometries() {
  const lift = 0.07           // 几何以工件底面为原点
  const flange = (fin: boolean) => {
    if (!fin) return mergeColored([{ geo: cylG(0.13, 0.116), color: RAW, pos: [0, lift, 0] }, { geo: new THREE.CylinderGeometry(0.12, 0.13, 0.012, 32), color: RAW, pos: [0, 0.134, 0] }, { geo: new THREE.CylinderGeometry(0.13, 0.12, 0.012, 32), color: RAW, pos: [0, 0.006, 0] }])
    const it: Parameters<typeof mergeColored>[0] = [
      { geo: cylG(0.13, 0.05, 40), color: FIN, pos: [0, 0.025, 0] }, { geo: cylG(0.078, 0.09, 32), color: FIN, pos: [0, 0.095, 0] },
      { geo: cylG(0.045, 0.002, 24), color: BORE, pos: [0, 0.1405, 0] }, { geo: cylG(0.084, 0.012, 32), color: EDGE, pos: [0, 0.056, 0] }]
    for (let i = 0; i < 6; i++) it.push({ geo: cylG(0.013, 0.002, 12), color: BORE, pos: [Math.cos((i * Math.PI) / 3) * 0.106, 0.051, Math.sin((i * Math.PI) / 3) * 0.106] })
    return mergeColored(it)
  }
  const valve = (fin: boolean) => {
    if (!fin) return mergeColored([{ geo: new THREE.BoxGeometry(0.25, 0.124, 0.21), color: RAW, pos: [0, lift, 0] }, { geo: new THREE.BoxGeometry(0.235, 0.14, 0.195), color: RAW, pos: [0, lift, 0] }])
    return mergeColored([
      { geo: new THREE.BoxGeometry(0.24, 0.1, 0.19), color: FIN, pos: [0, 0.05, 0] }, { geo: cylG(0.062, 0.04, 28), color: FIN, pos: [0, 0.12, 0] },
      { geo: cylG(0.036, 0.002, 20), color: BORE, pos: [0, 0.1405, 0] }, { geo: cylG(0.045, 0.012, 24), color: EDGE, pos: [0, 0.052, 0.098], rot: [Math.PI / 2, 0, 0] },
      { geo: cylG(0.03, 0.002, 20), color: BORE, pos: [0, 0.052, 0.105], rot: [Math.PI / 2, 0, 0] },
      ...[-1, 1].flatMap((a) => [-1, 1].map((b) => ({ geo: cylG(0.01, 0.002, 10), color: BORE, pos: [a * 0.098, 0.101, b * 0.072] as [number, number, number] })))])
  }
  const bearing = (fin: boolean) => {
    const c = fin ? FIN : RAW
    const it: Parameters<typeof mergeColored>[0] = [
      { geo: new THREE.BoxGeometry(0.26, 0.035, 0.16), color: c, pos: [0, 0.0175, 0] }, { geo: cylG(0.068, 0.13, 32), color: c, pos: [0, 0.072, 0], rot: [Math.PI / 2, 0, 0] },
      { geo: new THREE.BoxGeometry(0.136, 0.05, 0.13), color: c, pos: [0, 0.045, 0] }]
    if (fin) it.push({ geo: cylG(0.042, 0.133, 28), color: BORE, pos: [0, 0.072, 0], rot: [Math.PI / 2, 0, 0] },
      ...[-1, 1].map((s) => ({ geo: cylG(0.014, 0.002, 12), color: BORE, pos: [s * 0.1, 0.0365, 0] as [number, number, number] })))
    return mergeColored(it)
  }
  return { raw: [flange(false), valve(false), bearing(false)], fin: [flange(true), valve(true), bearing(true)] }
}

/** 物流料箱：薄壁、加强筋与翻边，原点在箱底 */
export function toteGeometry(L: number, W: number, H: number) {
  const m = new THREE.Material(), b = new Batch(), t = 0.016
  b.box(m, L, 0.02, W, 0, 0.01, 0)
  for (const s of [-1, 1]) {
    b.box(m, L, H, t, 0, H / 2, s * (W / 2 - t / 2)).box(m, t, H, W, s * (L / 2 - t / 2), H / 2, 0)
    b.box(m, L + 0.03, 0.028, 0.03, 0, H - 0.014, s * (W / 2)).box(m, 0.03, 0.028, W + 0.03, s * (L / 2), H - 0.014, 0)
    for (let i = 0; i < 5; i++) b.box(m, 0.014, H - 0.05, 0.012, -L / 2 + 0.1 + (i * (L - 0.2)) / 4, H / 2 - 0.01, s * (W / 2 + 0.004))
    for (let i = 0; i < 4; i++) b.box(m, 0.012, H - 0.05, 0.014, s * (L / 2 + 0.004), H / 2 - 0.01, -W / 2 + 0.1 + (i * (W - 0.2)) / 3)
  }
  return (b.build().children[0] as THREE.Mesh).geometry
}

/** 空箱供给机 */
export class DispenserModel {
  group: THREE.Group
  private stack: InstancePool
  constructor(m: Materials, private L: Layout, toteGeo: THREE.BufferGeometry) {
    const x = L.TOTE_FEED_X, z = L.TOTE_Z, b = new Batch(), H = 2.55
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) b.box(m.teal, 0.07, H, 0.07, x + sx * 0.46, H / 2, z + sz * 0.45).box(m.dark, 0.14, 0.015, 0.14, x + sx * 0.46, 0.01, z + sz * 0.45)
    for (const y of [1.02, H]) for (const s of [-1, 1]) b.box(m.teal, 0.92, 0.06, 0.05, x, y, z + s * 0.45).box(m.teal, 0.05, 0.06, 0.9, x + s * 0.46, y, z)
    for (const s of [-1, 1]) b.rbox(m.dark, 0.2, 0.07, 0.12, x, 1.1, z + s * 0.4, 0.01)
    this.group = new THREE.Group()
    this.group.add(b.build())
    this.stack = new InstancePool(toteGeo, m.tote, 14)
    this.group.add(this.stack.mesh)
  }
  set(stock: number, disp: number) {
    const { TOTE_FEED_X: x, TOTE_Z: z, TOTE_Y } = this.L
    this.stack.begin()
    for (let i = 0; i < stock; i++) this.stack.put(x, i === 0 && disp > 0 ? 1.1 - (1.1 - TOTE_Y) * disp : 1.1 + (i - (disp > 0 ? 1 : 0) * disp) * 0.115, z)
    this.stack.end()
  }
}

/** 不合格品箱 */
export function ngStation(id: 'rework' | 'scrap', m: Materials, L: Layout): Device {
  const x = id === 'rework' ? L.REWORK_X : L.SCRAP_X, z = L.NG_Z, d = device(id, id === 'rework' ? [x - 0.5, 1.0, z + 0.5] : [x + 0.75, 1.0, z + 0.5])
  const b = new Batch(), y = L.NG_BOX_Y
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) b.box(m.aluminium, 0.05, y - 0.03, 0.05, x + sx * 0.32, (y - 0.03) / 2, z + sz * 0.32)
  b.box(m.aluminium, 0.72, 0.04, 0.72, x, y - 0.03, z)
  d.group.add(b.build())
  const box = new THREE.Mesh(toteGeometry(0.72, 0.72, 0.44), id === 'rework' ? m.toteRework : m.toteScrap)
  box.position.set(x, y - 0.012, z)
  box.castShadow = box.receiveShadow = true
  const tag = new THREE.Mesh(new THREE.PlaneGeometry(0.34, 0.13), new THREE.MeshStandardMaterial({ map: textTexture([id === 'rework' ? '返修品' : '报废品'], 256, 96, '#f0f0ec', '#1c1f21', 52), roughness: 0.7 }))
  tag.position.set(x, y + 0.2, z + 0.375)
  d.group.add(box, tag)
  return d
}

/** 立体仓库货架 */
export function rackModel(m: Materials, L: Layout): Device {
  const x0 = L.RACK_X0 - L.RACK_PITCH_X / 2, n = L.RACK_COLS, w = n * L.RACK_PITCH_X, H = L.RACK_Y0 + L.RACK_LEVELS * L.RACK_PITCH_Y + 0.1
  const d = device('rack', [x0 + w - 0.5, H + 0.35, L.RACK_Z]), b = new Batch(), zf = L.RACK_Z + 0.36, zb = L.RACK_Z - 0.36
  for (let i = 0; i <= n; i++) {
    const x = x0 + i * L.RACK_PITCH_X
    for (const z of [zf, zb]) b.box(m.rackBlue, 0.07, H, 0.06, x, H / 2, z).box(m.dark, 0.13, 0.012, 0.13, x, 0.008, z)
    for (let k = 0; k < 6; k++) b.box(m.rackBlue, 0.03, 0.03, 0.72, x, 0.3 + (k * (H - 0.5)) / 5, L.RACK_Z)
    for (let k = 0; k < 5; k++) {
      const dy = (H - 0.5) / 5, a = Math.atan2(dy, 0.72)
      b.box(m.rackBlue, 0.022, 0.022, Math.hypot(0.72, dy), x, 0.3 + (k + 0.5) * dy, L.RACK_Z, [k % 2 ? a : -a, 0, 0])
    }
  }
  for (let l = 0; l < L.RACK_LEVELS; l++) {
    const y = L.RACK_Y0 + l * L.RACK_PITCH_Y - 0.055
    for (const z of [zf, zb]) b.box(m.rackBeam, w, 0.09, 0.04, x0 + w / 2, y, z)
    for (let i = 0; i < n; i++) for (const s of [-1, 1]) b.box(m.steel, 0.09, 0.02, 0.72, x0 + (i + 0.5) * L.RACK_PITCH_X + s * 0.36, y + 0.045, L.RACK_Z)
  }
  b.box(m.rackBlue, w, 0.05, 0.05, x0 + w / 2, H, zb).box(m.rackBlue, w, 0.05, 0.05, x0 + w / 2, H, zf)
  d.group.add(b.build())
  return d
}

/** 巷道堆垛机 */
export class CraneModel {
  dev: Device
  private body = new THREE.Group()
  private lift = new THREE.Group()
  private fork1: THREE.Object3D
  private fork2: THREE.Object3D
  readonly H = 4.75
  constructor(m: Materials, L: Layout) {
    this.dev = device('crane', [0, 0, 0])
    const H = this.H, r = new Batch(), a = L.RACK_X0 - 1.2, e = L.RACK_X0 + L.RACK_COLS * L.RACK_PITCH_X + 0.2, z = L.AISLE_Z
    r.box(m.steel, e - a, 0.07, 0.07, (a + e) / 2, 0.035, z).box(m.dark, e - a, 0.012, 0.22, (a + e) / 2, 0.006, z)
    r.box(m.structure, e - a, 0.09, 0.09, (a + e) / 2, H + 0.12, z)
    for (const x of [a, e]) r.box(m.yellow, 0.12, 0.34, 0.3, x, 0.17, z).cyl(m.black, 0.07, 0.12, x + (x === a ? 0.1 : -0.1), 0.2, z, 'x')
    for (let x = a + 0.4; x < e; x += 2.4) r.box(m.structure, 0.05, 0.05, 1.7, x, H + 0.14, z - 0.8)
    this.dev.group.add(r.build(), this.body)
    const b = new Batch()
    b.rbox(m.yellow, 1.75, 0.2, 0.32, 0, 0.2, 0, 0.02)
    for (const s of [-1, 1]) {
      b.cyl(m.dark, 0.11, 0.09, s * 0.72, 0.13, 0, 'z').rbox(m.yellow, 0.13, H - 0.2, 0.18, s * 0.56, H / 2 + 0.1, 0, 0.015)
      b.box(m.steel, 0.02, H - 0.4, 0.06, s * 0.485, H / 2 + 0.1, 0).cyl(m.dark, 0.05, 0.12, s * 0.56, H + 0.12, 0.07)
    }
    b.rbox(m.yellow, 1.25, 0.14, 0.18, 0, H, 0, 0.02)
    b.rbox(m.white, 0.42, 0.9, 0.34, -0.93, 0.78, 0, 0.015).box(m.dark, 0.3, 0.2, 0.01, -0.93, 1.02, 0.176)
    b.cyl(m.dark, 0.09, 0.3, 0.86, 0.5, 0, 'z').rbox(m.grey, 0.22, 0.24, 0.2, 0.86, 0.42, 0, 0.02)
    for (const s of [-1, 1]) b.cyl(m.chrome, 0.008, H - 0.5, s * 0.46, H / 2 + 0.2, 0.05, 'y', 0.008, 6)
    this.body.add(b.build(), this.lift)
    const c = new Batch()
    c.rbox(m.dark, 0.98, 0.07, 0.6, 0, -0.1, 0, 0.01)
    for (const s of [-1, 1]) c.rbox(m.dark, 0.06, 0.42, 0.3, s * 0.46, 0.08, 0, 0.01)
    this.lift.add(c.build())
    const f1 = new Batch(), f2 = new Batch()
    for (const s of [-1, 1]) {
      f1.box(m.steel, 0.1, 0.025, 0.62, s * 0.2, -0.048, 0)
      f2.box(m.chrome, 0.08, 0.025, 0.62, s * 0.2, -0.02, 0)
    }
    this.fork1 = f1.build()
    this.fork2 = f2.build()
    this.lift.add(this.fork1, this.fork2)
    this.body.position.z = z
  }
  set(x: number, y: number, f: number) {
    this.body.position.x = x
    this.lift.position.y = y
    this.fork1.position.z = f * 0.5
    this.fork2.position.z = f
    this.dev.label.set(x, this.H + 0.55, this.body.position.z)
  }
}
