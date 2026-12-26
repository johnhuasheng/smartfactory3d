import * as THREE from 'three'
import type { Layout } from '../types'
import { Batch } from './builder'
import type { Device } from './equipment'
import { textTexture, type Materials } from './materials'

/** 大臂轮廓：两端圆弧、中部收腰 */
function armShape(len: number, r0: number, r1: number) {
  const s = new THREE.Shape()
  s.absarc(0, 0, r0, Math.PI, 0, false)
  s.bezierCurveTo(r0 * 0.72, len * 0.35, r1 * 0.8, len * 0.6, r1, len)
  s.absarc(0, len, r1, 0, Math.PI, false)
  s.bezierCurveTo(-r1 * 0.8, len * 0.6, -r0 * 0.72, len * 0.35, -r0, 0)
  return s
}
const extrude = (s: THREE.Shape, depth: number, bevel = 0.018) => {
  const g = new THREE.ExtrudeGeometry(s, { depth: depth - 2 * bevel, bevelEnabled: true, bevelSize: bevel, bevelThickness: bevel, bevelSegments: 3, curveSegments: 20 })
  g.translate(0, 0, -depth / 2 + bevel)
  return g
}

/**
 * 六轴机械臂。关节层级与后端运动学一致：
 * 基座 → J1(绕 y) → J2 → J3(绕 -z) → J4(绕 x) → J5(绕 -z) → J6(绕 x) → 夹爪。
 */
export class RobotModel {
  dev: Device
  private j: THREE.Group[] = []
  private fingers: THREE.Object3D[] = []
  readonly tcp = new THREE.Object3D()

  constructor(m: Materials, L: Layout) {
    const G = L.ROBOT
    const root = new THREE.Group()
    root.userData.device = 'robot'
    root.position.set(L.ROBOT_X, 0, L.ROBOT_Z)
    root.rotation.y = Math.PI
    this.dev = { group: root, label: new THREE.Vector3(L.ROBOT_X, 2.75, L.ROBOT_Z) }

    const b = new Batch()
    b.box(m.dark, 0.86, 0.03, 0.86, 0, 0.015, 0).rbox(m.grey, 0.66, 0.2, 0.66, 0, 0.13, 0, 0.03).cyl(m.orange, 0.27, 0.17, 0, 0.31, 0, 'y', 0.25, 40)
    for (const x of [-1, 1]) for (const z of [-1, 1]) b.cyl(m.steel, 0.024, 0.03, x * 0.37, 0.04, z * 0.37, 'y', 0.024, 6)
    b.rbox(m.dark, 0.16, 0.14, 0.24, -0.36, 0.3, 0, 0.02).pipe(m.black, 0.026, [[-0.42, 0.3, 0.05], [-0.62, 0.22, 0.05], [-0.7, 0.05, 0.05], [-0.9, 0.03, 0.05]])
    root.add(b.build())

    const joint = (parent: THREE.Object3D, x: number, y: number, z = 0) => {
      const g = new THREE.Group()
      g.position.set(x, y, z)
      parent.add(g)
      this.j.push(g)
      return g
    }

    // J1 转台
    const j1 = joint(root, 0, 0)
    const c = new Batch()
    c.cyl(m.dark, 0.262, 0.03, 0, 0.41, 0, 'y', 0.262, 40).cyl(m.orange, 0.25, 0.14, 0, 0.49, 0, 'y', 0.225, 40)
    c.rbox(m.orange, 0.42, 0.3, 0.2, 0.04, 0.66, 0.0, 0.05).rbox(m.orange, 0.34, 0.4, 0.12, G.a1 - 0.03, G.h0 - 0.06, -0.19, 0.05)
    c.cyl(m.dark, 0.085, 0.3, -0.13, 0.72, 0.17, 'y', 0.085).cyl(m.black, 0.088, 0.04, -0.13, 0.88, 0.17).rbox(m.dark, 0.14, 0.12, 0.1, -0.13, 0.6, 0.17, 0.02)
    c.cyl(m.dark, 0.16, 0.06, G.a1, G.h0, -0.27, 'z', 0.16, 36).cyl(m.dark, 0.1, 0.16, G.a1, G.h0, -0.37, 'z', 0.1, 28).cyl(m.black, 0.103, 0.03, G.a1, G.h0, -0.46, 'z', 0.103, 28)
    j1.add(c.build())

    // J2 大臂
    const j2 = joint(j1, G.a1, G.h0)
    const u = new Batch()
    u.add(extrude(armShape(G.a2, 0.17, 0.135), 0.16), m.orange, [0, 0, 0])
    u.cyl(m.dark, 0.142, 0.2, 0, 0, 0.005, 'z', 0.142, 36).cyl(m.grey, 0.06, 0.215, 0, 0, 0.005, 'z', 0.06, 20)
    for (let i = 0; i < 8; i++) u.cyl(m.steel, 0.009, 0.212, Math.cos((i * Math.PI) / 4) * 0.112, Math.sin((i * Math.PI) / 4) * 0.112, 0.005, 'z', 0.009, 6)
    u.pipe(m.black, 0.021, [[-0.12, -0.05, 0.12], [-0.13, 0.2, 0.125], [-0.09, 0.5, 0.125], [-0.1, 0.8, 0.125], [-0.06, G.a2 + 0.1, 0.13]])
    for (const y of [0.24, 0.62]) u.box(m.dark, 0.09, 0.03, 0.07, -0.1, y, 0.11)
    j2.add(u.build())
    const tag = new THREE.Mesh(new THREE.PlaneGeometry(0.34, 0.085), new THREE.MeshStandardMaterial({ map: textTexture(['SF-R20'], 256, 64, 'rgba(0,0,0,0)', '#20140c', 46), transparent: true, roughness: 0.5 }))
    tag.position.set(0, G.a2 / 2, -0.0815)
    tag.rotation.set(0, Math.PI, Math.PI / 2)
    j2.add(tag)

    // J3 肘部
    const j3 = joint(j2, 0, G.a2)
    const e = new Batch()
    e.cyl(m.dark, 0.118, 0.2, 0, 0, 0.0, 'z', 0.118, 36).cyl(m.orange, 0.13, 0.13, 0, 0, -0.145, 'z', 0.13, 36)
    e.rbox(m.orange, 0.34, 0.24, 0.2, -0.02, G.a3 - 0.015, -0.15 + 0.02, 0.05)
    e.cyl(m.orange, 0.098, 0.26, 0.2, G.a3, 0, 'x', 0.108, 36).rbox(m.orange, 0.2, 0.2, 0.24, 0.05, G.a3, -0.04, 0.05)
    e.cyl(m.dark, 0.062, 0.2, -0.24, G.a3 + 0.045, -0.08, 'x', 0.062).cyl(m.dark, 0.062, 0.2, -0.24, G.a3 - 0.06, -0.17, 'x', 0.062)
    j3.add(e.build())

    // J4 小臂
    const j4 = joint(j3, 0, G.a3)
    const f = new Batch(), L4 = G.d4
    f.cyl(m.dark, 0.1, 0.025, 0.345, 0, 0, 'x', 0.1, 36).cyl(m.orange, 0.072, L4 - 0.5, 0.36 + (L4 - 0.5) / 2, 0, 0, 'x', 0.092, 36)
    for (const s of [-1, 1]) f.rbox(m.orange, 0.24, 0.13, 0.045, L4 - 0.06, 0, s * 0.078, 0.02)
    f.rbox(m.orange, 0.09, 0.145, 0.19, L4 - 0.17, 0, 0, 0.025)
    for (const s of [-1, 1]) f.cyl(m.dark, 0.05, 0.016, L4, 0, s * 0.106, 'z', 0.05, 28)
    f.pipe(m.black, 0.014, [[0.3, 0.11, 0.05], [0.5, 0.13, 0.05], [0.75, 0.12, 0.05], [0.9, 0.09, 0.04]])
    j4.add(f.build())

    // J5 腕部
    const j5 = joint(j4, L4, 0)
    const w = new Batch()
    w.cyl(m.dark, 0.056, 0.106, 0, 0, 0, 'z', 0.056, 28).cyl(m.orange, 0.052, 0.08, 0.05, 0, 0, 'x', 0.052, 28)
    j5.add(w.build())

    // J6 法兰与平行夹爪
    const j6 = joint(j5, 0, 0)
    const k = new Batch()
    k.cyl(m.steel, 0.05, 0.022, 0.1, 0, 0, 'x', 0.05, 28).cyl(m.dark, 0.062, 0.03, 0.125, 0, 0, 'x', 0.062, 28)
    k.rbox(m.dark, 0.07, 0.2, 0.11, 0.175, 0, 0, 0.012).box(m.steel, 0.02, 0.34, 0.05, 0.212, 0, 0).box(m.teal, 0.03, 0.205, 0.112, 0.175, 0, 0)
    j6.add(k.build())
    for (const s of [-1, 1]) {
      const g = new Batch()
      g.rbox(m.dark, 0.035, 0.05, 0.08, 0.232, s * 0.012, 0, 0.006).box(m.aluminium, 0.17, 0.016, 0.075, 0.31, 0, 0).box(m.black, 0.07, 0.006, 0.07, 0.36, -s * 0.01, 0)
      const o = g.build()
      this.fingers.push(o)
      j6.add(o)
    }
    this.tcp.position.set(G.d6, 0, 0)
    this.tcp.rotation.z = Math.PI / 2          // 工件坐标系 y 轴朝上
    j6.add(this.tcp)
  }

  set(q: number[], grip: number) {
    const r = THREE.MathUtils.degToRad
    this.j[0].rotation.y = r(q[0])
    this.j[1].rotation.z = -r(q[1])
    this.j[2].rotation.z = -r(q[2])
    this.j[3].rotation.x = r(q[3])
    this.j[4].rotation.z = -r(q[4])
    this.j[5].rotation.x = r(q[5])
    this.fingers.forEach((f, i) => { f.position.y = (i ? 1 : -1) * (0.17 - 0.027 * grip) })
  }
}
