import * as THREE from 'three'
import type { Layout } from '../types'
import { Batch } from './builder'
import { contactShadowTexture, floorShadeTexture, textTexture, type Materials } from './materials'

export const HALL = { x0: -16, x1: 20, z0: -8, z1: 22, h: 8 }

/** 厂房：地面、墙体、钢结构、照明、警戒线与设备分区 */
export function createBuilding(m: Materials, L: Layout) {
  const root = new THREE.Group()
  const { x0, x1, z0, z1, h } = HALL
  const w = x1 - x0, d = z1 - z0, cx = (x0 + x1) / 2, cz = (z0 + z1) / 2

  // ---- 地面与标线 ----
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(w, d), m.floor)
  floor.rotation.x = -Math.PI / 2
  floor.position.set(cx, 0, cz)
  floor.receiveShadow = true
  root.add(floor)

  const g = new Batch()
  const flat = (mat: THREE.Material, x: number, z: number, lw: number, ld: number, uv?: number) => {
    const p = new THREE.PlaneGeometry(lw, ld)
    if (uv) {
      const a = p.attributes.uv
      for (let i = 0; i < a.count; i++) a.setXY(i, (a.getX(i) * lw) / uv, (a.getY(i) * ld) / uv)
    }
    g.add(p, mat, [x, 0.004, z], [-Math.PI / 2, 0, 0])
  }
  const frame = (mat: THREE.Material, ax: number, az: number, bx: number, bz: number, t: number, uv?: number) => {
    flat(mat, (ax + bx) / 2, az, bx - ax + t, t, uv)
    flat(mat, (ax + bx) / 2, bz, bx - ax + t, t, uv)
    flat(mat, ax, (az + bz) / 2, t, bz - az - t, uv)
    flat(mat, bx, (az + bz) / 2, t, bz - az - t, uv)
  }
  flat(m.zone, -4, -0.45, 16.2, 3.7)                       // 加工检测区
  frame(m.lineYellow, -12.1, -2.3, 2.0, 1.4, 0.09)
  frame(m.hazard, 2.35, -2.45, 6.75, 2.5, 0.16, 0.45)      // 机器人作业区
  frame(m.hazard, 8.05, -4.95, 16.55, -2.2, 0.16, 0.45)    // 堆垛机巷道
  flat(m.walkway, cx, 6.0, w - 1, 1.7)                     // 人行通道
  flat(m.lineWhite, cx, 5.1, w - 1, 0.09)
  flat(m.lineWhite, cx, 6.9, w - 1, 0.09)
  frame(m.lineYellow, L.OUT_X - 1.1, 1.7, L.OUT_X + 1.1, 4.3, 0.08)
  for (let i = 0; i < 9; i++) flat(m.lineWhite, -0.6 + i * 0.32, 4.6, 0.18, 0.7)   // 斑马线
  root.add(g.build({ cast: false }))

  const mark = (text: string, x: number, z: number, lw: number, fg = '#e4e8e7') => {
    const t = textTexture([text], 512, 96, 'rgba(0,0,0,0)', fg, 60)
    const p = new THREE.Mesh(new THREE.PlaneGeometry(lw, (lw * 96) / 512),
      new THREE.MeshStandardMaterial({ map: t, transparent: true, roughness: 0.7, polygonOffset: true, polygonOffsetFactor: -3, polygonOffsetUnits: -3 }))
    p.rotation.x = -Math.PI / 2
    p.position.set(x, 0.006, z)
    p.receiveShadow = true
    root.add(p)
  }
  mark('人行通道', -9, 6.0, 3)
  mark('人行通道', 6, 6.0, 3)
  mark('出库区', L.OUT_X + 0.02, 4.0, 2, '#e0b84a')

  // ---- 墙体（单面，仅朝向室内可见，外部视角不遮挡） ----
  const wall = (len: number, x: number, z: number, ry: number) => {
    const grp = new THREE.Group()
    const seg = (y0: number, y1: number, mat: THREE.Material, rep = 0) => {
      const p = new THREE.PlaneGeometry(len, y1 - y0)
      if (rep) {
        const a = p.attributes.uv
        for (let i = 0; i < a.count; i++) a.setX(i, a.getX(i) * rep)
      }
      const me = new THREE.Mesh(p, mat)
      me.position.y = (y0 + y1) / 2
      me.receiveShadow = true
      grp.add(me)
    }
    seg(0, 1.2, m.wallLow)
    seg(1.2, 5.2, m.wall, len / 1.2)
    seg(5.2, 6.6, m.glassWin)
    seg(6.6, h, m.wall, len / 1.2)
    grp.position.set(x, 0, z)
    grp.rotation.y = ry
    root.add(grp)
  }
  wall(w, cx, z0, 0)
  wall(w, cx, z1, Math.PI)
  wall(d, x0, cz, Math.PI / 2)
  wall(d, x1, cz, -Math.PI / 2)

  // ---- 钢结构 ----
  const back = new Batch(), front = new Batch(), roof = new Batch()
  const column = (b: Batch, x: number, z: number) => {
    b.box(m.structure, 0.32, h, 0.03, x, h / 2, z - 0.15).box(m.structure, 0.32, h, 0.03, x, h / 2, z + 0.15)
      .box(m.structure, 0.03, h, 0.3, x, h / 2, z).box(m.structure, 0.55, 0.04, 0.55, x, 0.02, z)
    b.box(m.yellow, 0.36, 1.1, 0.36, x, 0.6, z)
    for (const y of [0.3, 0.6, 0.9]) b.box(m.black, 0.365, 0.12, 0.365, x, y, z)
  }
  const xs: number[] = []
  for (let x = x0 + 0.3; x <= x1; x += (w - 0.6) / 6) xs.push(x)
  for (const x of xs) {
    column(back, x, z0 + 0.3)
    column(front, x, z1 - 0.3)
    // 桁架
    const zl = z0 + 0.3, zr = z1 - 0.3, n = 16, step = (zr - zl) / n
    roof.box(m.structure, 0.14, 0.14, zr - zl, x, h - 0.1, cz).box(m.structure, 0.12, 0.12, zr - zl, x, h - 1.0, cz)
    for (let i = 0; i < n; i++) {
      const a = zl + i * step, up = i % 2 === 0
      const ang = Math.atan2(0.9, step)
      roof.box(m.structure, 0.07, 0.07, Math.hypot(step, 0.9), x, h - 0.55, a + step / 2, [up ? -ang : ang, 0, 0])
      roof.box(m.structure, 0.06, 0.9, 0.06, x, h - 0.55, a)
    }
  }
  for (let z = z0 + 1; z < z1; z += 1.8) roof.box(m.structure, w, 0.12, 0.08, cx, h, z)
  // 墙面横梁、窗框
  for (const y of [1.2, 5.2, 6.6]) back.box(m.structure, w, 0.1, 0.08, cx, y, z0 + 0.04)
  for (let x = x0 + 1.5; x < x1; x += 1.5) back.box(m.structure, 0.05, 1.4, 0.05, x, 5.9, z0 + 0.03)
  // 通风管、桥架
  back.cyl(m.aluminium, 0.32, w - 2, cx, 4.55, z0 + 0.75, 'x', 0.32, 28)
  for (let x = x0 + 2; x < x1 - 1; x += 3) {
    back.cyl(m.grey, 0.345, 0.07, x, 4.55, z0 + 0.75, 'x', 0.345, 28)
    back.box(m.structure, 0.04, 0.75, 0.04, x + 0.3, 5.1, z0 + 0.75)
    back.box(m.dark, 0.5, 0.05, 0.28, x + 1.5, 4.24, z0 + 0.78)
  }
  back.box(m.grey, w - 2, 0.09, 0.4, cx, 3.6, z0 + 0.35)
  for (const [mat, dy] of [[m.teal, 0], [m.yellow, 0.16]] as const) back.cyl(mat, 0.045, w - 2, cx, 2.9 + dy, z0 + 0.2, 'x', 0.045, 10)

  // ---- 工业照明 ----
  const lamps = new Batch()
  const spots: [number, number][] = []
  for (let x = x0 + 4; x < x1; x += 5.6) for (const z of [-4.5, 1.2, 7.5, 13.8, 19.4]) {
    spots.push([(x - x0) / w, (z - z0) / d])
    lamps.cyl(m.dark, 0.14, 0.24, x, h - 1.28, z).cyl(m.grey, 0.34, 0.16, x, h - 1.46, z, 'y', 0.16)
    lamps.cyl(m.lamp, 0.31, 0.02, x, h - 1.55, z)
    lamps.cyl(m.black, 0.012, 0.3, x, h - 1.05, z)
  }
  const shade = new THREE.Mesh(new THREE.PlaneGeometry(w, d),
    new THREE.MeshBasicMaterial({ map: floorShadeTexture(w, d, spots), transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4 }))
  shade.rotation.x = -Math.PI / 2
  shade.position.set(cx, 0.008, cz)
  root.add(shade)
  const roofPlane = new THREE.Mesh(new THREE.PlaneGeometry(w, d), m.roof)
  roofPlane.rotation.x = Math.PI / 2
  roofPlane.position.set(cx, h + 0.08, cz)
  const roofGroup = new THREE.Group()
  roofGroup.add(roof.build({ cast: false }), lamps.build({ cast: false }), roofPlane)
  const frontGroup = front.build({ cast: false })
  root.add(back.build(), frontGroup, roofGroup)

  /** 相机位于屋面以上或前墙以外时隐藏遮挡结构 */
  const cull = (cam: THREE.Vector3, mirror = false) => {
    // 地面反射从下往上看，屋面和灯具始终可见
    roofGroup.visible = mirror || cam.y < h - 0.2
    frontGroup.visible = mirror || (cam.z < z1 - 0.6 && cam.y < h)
  }
  return { root, cull }
}

/** 辅助设施：围栏、控制柜、原料托盘、消防器材 */
export function createProps(m: Materials, L: Layout) {
  const root = new THREE.Group()
  const b = new Batch()

  // 机器人单元围栏
  const H = 1.7
  const fence = (ax: number, az: number, bx: number, bz: number) => {
    const len = Math.hypot(bx - ax, bz - az), n = Math.max(1, Math.round(len / 1.1)), ry = -Math.atan2(bz - az, bx - ax)
    for (let i = 0; i <= n; i++) {
      const x = ax + ((bx - ax) * i) / n, z = az + ((bz - az) * i) / n
      b.box(m.yellow, 0.05, H + 0.1, 0.05, x, H / 2 + 0.05, z).box(m.dark, 0.13, 0.015, 0.13, x, 0.01, z)
    }
    const p = new THREE.PlaneGeometry(len, H - 0.2)
    const uv = p.attributes.uv
    for (let i = 0; i < uv.count; i++) uv.setXY(i, (uv.getX(i) * len) / 0.075, (uv.getY(i) * (H - 0.2)) / 0.075)
    b.add(p, m.fence, [(ax + bx) / 2, H / 2 + 0.1, (az + bz) / 2], [0, ry, 0])
    for (const y of [0.2, H]) b.box(m.dark, len, 0.025, 0.025, (ax + bx) / 2, y, (az + bz) / 2, [0, ry, 0])
  }
  fence(2.35, 2.5, 5.6, 2.5)
  fence(6.75, -0.9, 6.75, 2.5)
  fence(2.35, 0.75, 2.35, 2.5)

  // 主控制柜
  const cx = -1.6, cz = -5.6
  for (let i = 0; i < 3; i++) {
    const x = cx + i * 0.92
    b.rbox(m.white, 0.9, 2.0, 0.6, x, 1.1, cz, 0.015).box(m.dark, 0.9, 0.1, 0.6, x, 0.05, cz)
    b.box(m.grey, 0.82, 1.86, 0.012, x, 1.11, cz + 0.305).box(m.black, 0.025, 0.16, 0.03, x + 0.34, 1.1, cz + 0.32)
    for (let k = 0; k < 5; k++) b.box(m.dark, 0.4, 0.014, 0.01, x, 0.3 + k * 0.035, cz + 0.314)
  }
  b.box(m.black, 0.46, 0.34, 0.02, cx + 0.92, 1.62, cz + 0.315)
  for (let i = 0; i < 4; i++) b.cyl([m.teal, m.red, m.yellow, m.grey][i], 0.018, 0.03, cx + 0.77 + i * 0.1, 1.36, cz + 0.32, 'z')
  // 电缆桥架：控制柜 -> 产线
  b.box(m.grey, 0.3, 0.07, 3.0, cx, 2.9, cz + 1.4).box(m.grey, 0.3, 0.75, 0.07, cx, 2.52, cz)
  b.box(m.grey, 15.6, 0.07, 0.3, -3.6, 2.9, -2.65)
  for (const x of [-11, -7, -2.6, 1.2, 4]) b.box(m.structure, 0.07, 2.9, 0.07, x, 1.45, -2.65).box(m.dark, 0.2, 0.02, 0.2, x, 0.01, -2.65)
  b.pipe(m.black, 0.022, [[-4.6, 2.9, -2.6], [-4.6, 2.75, -2.2], [-4.6, 2.3, -1.0]])
  b.pipe(m.black, 0.022, [[-0.6, 2.9, -2.6], [-0.6, 2.8, -1.6], [-0.6, 2.1, -0.4]])
  b.pipe(m.black, 0.022, [[4, 2.9, -2.6], [4.4, 1.5, -2.5], [4.6, 0.08, -2.1], [4.6, 0.06, -0.5]])

  // 原料托盘
  const pallet = (x: number, z: number) => {
    for (const dz of [-0.45, 0, 0.45]) b.box(m.wood, 1.2, 0.09, 0.1, x, 0.07, z + dz)
    for (let i = 0; i < 6; i++) b.box(m.wood, 0.14, 0.022, 1.0, x - 0.52 + i * 0.208, 0.126, z)
  }
  const bars = (x: number, z: number, rows: number) => {
    pallet(x, z)
    for (let r = 0; r < rows; r++) for (let i = 0; i < 4; i++) for (let k = 0; k < 3; k++)
      b.cyl(m.grey, 0.128, 0.13, x - 0.42 + i * 0.28, 0.21 + r * 0.14, z - 0.3 + k * 0.3, 'y', 0.128, 20)
  }
  bars(-13.4, -2.2, 4)
  bars(-13.4, -3.8, 5)
  bars(-13.4, -0.6, 2)
  for (const [x, z] of [[14.4, 1.6], [16.0, 1.6], [16.0, 3.0]]) pallet(x, z)
  for (let i = 0; i < 4; i++) for (const dz of [-0.3, 0.3]) b.rbox(m.tote, 0.62, 0.24, 0.52, 14.4 - 0.0, 0.27 + i * 0.25, 1.6 + dz, 0.03)
  // 人行通道护栏：斑马线与出库区留口
  const rail = (ax: number, bx: number, z: number) => {
    const n = Math.max(1, Math.round((bx - ax) / 1.5))
    for (let i = 0; i <= n; i++) {
      const x = ax + ((bx - ax) * i) / n
      b.box(m.yellow, 0.1, 0.62, 0.1, x, 0.31, z).box(m.dark, 0.2, 0.015, 0.2, x, 0.0075, z).box(m.black, 0.104, 0.07, 0.104, x, 0.52, z)
    }
    for (const y of [0.24, 0.5]) b.rbox(m.yellow, bx - ax, 0.13, 0.035, (ax + bx) / 2, y, z + 0.065, 0.012)
  }
  rail(-13.6, -1.2, 4.55)
  rail(2.6, 9.2, 4.55)

  // 维修工位：工作台、工具柜、洞洞板
  const wx = 3.3, wz = -7.1
  b.rbox(m.wood, 2.0, 0.05, 0.72, wx, 0.86, wz, 0.01).box(m.steel, 2.0, 0.012, 0.03, wx, 0.86, wz + 0.37)
  for (const sx of [-0.94, 0.94]) for (const sz of [-0.3, 0.3]) b.box(m.grey, 0.05, 0.84, 0.05, wx + sx, 0.42, wz + sz)
  b.box(m.grey, 1.9, 0.03, 0.6, wx, 0.22, wz).rbox(m.teal, 0.5, 0.56, 0.6, wx + 0.62, 0.54, wz, 0.012)
  for (let i = 0; i < 3; i++) b.box(m.dark, 0.44, 0.008, 0.01, wx + 0.62, 0.42 + i * 0.17, wz + 0.302).box(m.steel, 0.2, 0.014, 0.02, wx + 0.62, 0.47 + i * 0.17, wz + 0.31)
  b.box(m.grey, 2.0, 0.8, 0.03, wx, 1.42, wz - 0.36)
  for (let i = 0; i < 9; i++) b.box(i % 3 ? m.steel : m.dark, 0.035, 0.18 + (i % 4) * 0.07, 0.02, wx - 0.8 + i * 0.13, 1.5, wz - 0.33).box(m.red, 0.045, 0.1, 0.03, wx - 0.8 + i * 0.13, 1.34 - (i % 4) * 0.035, wz - 0.33)
  b.rbox(m.dark, 0.16, 0.14, 0.24, wx - 0.6, 0.95, wz + 0.16, 0.02).box(m.steel, 0.18, 0.05, 0.05, wx - 0.6, 1.03, wz + 0.2)      // 台虎钳
  for (let i = 0; i < 3; i++) b.rbox([m.tote, m.toteRework, m.tote][i], 0.22, 0.12, 0.3, wx + 0.28 + i * 0.25, 0.945, wz - 0.12, 0.01)
  b.rbox(m.red, 0.7, 0.86, 0.46, wx - 1.75, 0.53, wz, 0.015)
  for (let i = 0; i < 5; i++) b.box(m.steel, 0.6, 0.014, 0.02, wx - 1.75, 0.27 + i * 0.15, wz + 0.24)
  for (const sx of [-0.28, 0.28]) for (const sz of [-0.17, 0.17]) b.cyl(m.black, 0.05, 0.035, wx - 1.75 + sx, 0.05, wz + sz, 'x')

  // 手动液压托盘车，停在出库区旁
  const px = 14.4, pz = 3.3
  for (const s of [-0.18, 0.18]) b.rbox(m.yellow, 0.16, 0.05, 1.15, px + s, 0.13, pz, 0.01).cyl(m.black, 0.04, 0.09, px + s, 0.05, pz - 0.48, 'x')
  b.rbox(m.yellow, 0.54, 0.3, 0.14, px, 0.28, pz + 0.62, 0.03).cyl(m.dark, 0.05, 0.34, px, 0.3, pz + 0.76)
  for (const s of [-0.07, 0.07]) b.cyl(m.black, 0.09, 0.05, px + s, 0.09, pz + 0.78, 'x')
  b.box(m.dark, 0.035, 0.95, 0.035, px, 0.82, pz + 0.93, [0.3, 0, 0]).box(m.black, 0.34, 0.03, 0.03, px, 1.3, pz + 1.08).box(m.black, 0.03, 0.16, 0.03, px - 0.15, 1.23, pz + 1.06).box(m.black, 0.03, 0.16, 0.03, px + 0.15, 1.23, pz + 1.06)
  // 消防器材
  for (const x of [-9.7, 6.4]) {
    b.box(m.red, 0.62, 0.8, 0.22, x, 0.5, -7.75)
    b.cyl(m.red, 0.08, 0.42, x + 0.55, 0.25, -7.6).cyl(m.black, 0.03, 0.1, x + 0.55, 0.5, -7.6)
  }
  root.add(b.build())

  const sign = (lines: string[], x: number, y: number, z: number, w: number, h: number, bg: string, size: number) => {
    const s = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshStandardMaterial({ map: textTexture(lines, 512, Math.round((512 * h) / w), bg, '#eef2f1', size), roughness: 0.6 }))
    s.position.set(x, y, z)
    root.add(s)
  }
  sign(['安全第一  质量至上'], -6.85, 2.5, -7.7, 4.6, 0.52, '#1c6b62', 38)

  // 接地阴影
  const ct = contactShadowTexture()
  const sm = new THREE.MeshBasicMaterial({ map: ct, transparent: true, depthWrite: false, opacity: 0.75, polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4 })
  const sh = (x: number, z: number, w: number, d: number) => {
    const p = new THREE.Mesh(new THREE.PlaneGeometry(w * 1.7, d * 1.7), sm)
    p.rotation.x = -Math.PI / 2
    p.position.set(x, 0.008, z)
    root.add(p)
  }
  sh(L.CNC_X, 0, 2.4, 2.0); sh(L.ROBOT_X, L.ROBOT_Z, 0.8, 0.8); sh(cx + 0.92, cz, 2.8, 0.7); sh(L.REWORK_X, L.NG_Z, 0.7, 0.7); sh(L.SCRAP_X, L.NG_Z, 0.7, 0.7)
  sh(-13.4, -2.2, 1.2, 1); sh(-13.4, -3.8, 1.2, 1); sh(-13.4, -0.6, 1.2, 1); sh(12.3, L.RACK_Z, 7.8, 0.9); sh(L.FEED_X, -1, 0.7, 0.9)

  return { root, cabinet: { x: cx + 0.92, y: 1.1, z: cz } }
}
