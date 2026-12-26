import * as THREE from 'three'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'

type V3 = [number, number, number]
const AXIS = { x: new THREE.Euler(0, 0, Math.PI / 2), y: new THREE.Euler(), z: new THREE.Euler(Math.PI / 2, 0, 0) }

/** 静态几何批处理：按材质合并，减少绘制调用。 */
export class Batch {
  private bins = new Map<THREE.Material, THREE.BufferGeometry[]>()

  add(geo: THREE.BufferGeometry, mat: THREE.Material, pos: V3 = [0, 0, 0], rot: THREE.Euler | V3 = [0, 0, 0]) {
    let g = geo.index ? geo.toNonIndexed() : geo.clone()
    for (const n of Object.keys(g.attributes)) if (!['position', 'normal', 'uv'].includes(n)) g.deleteAttribute(n)
    const e = rot instanceof THREE.Euler ? rot : new THREE.Euler(...rot)
    g = g.applyMatrix4(new THREE.Matrix4().compose(new THREE.Vector3(...pos), new THREE.Quaternion().setFromEuler(e), new THREE.Vector3(1, 1, 1)))
    const list = this.bins.get(mat)
    if (list) list.push(g)
    else this.bins.set(mat, [g])
    return this
  }

  box(mat: THREE.Material, w: number, h: number, d: number, x: number, y: number, z: number, rot: V3 = [0, 0, 0]) {
    return this.add(new THREE.BoxGeometry(w, h, d), mat, [x, y, z], rot)
  }

  /** 圆角箱体，用于设备外壳 */
  rbox(mat: THREE.Material, w: number, h: number, d: number, x: number, y: number, z: number, r = 0.03, rot: V3 = [0, 0, 0]) {
    return this.add(new RoundedBoxGeometry(w, h, d, 2, Math.min(r, w / 2.01, h / 2.01, d / 2.01)), mat, [x, y, z], rot)
  }

  cyl(mat: THREE.Material, r: number, len: number, x: number, y: number, z: number, axis: 'x' | 'y' | 'z' = 'y', r2 = r, seg = 24) {
    return this.add(new THREE.CylinderGeometry(r2, r, len, seg), mat, [x, y, z], AXIS[axis])
  }

  /** 两点之间的圆管 */
  pipe(mat: THREE.Material, r: number, pts: V3[], seg = 8) {
    const path = new THREE.CatmullRomCurve3(pts.map((p) => new THREE.Vector3(...p)), false, 'catmullrom', 0.25)
    return this.add(new THREE.TubeGeometry(path, pts.length * 8, r, seg), mat)
  }

  build(opt: { cast?: boolean; receive?: boolean } = {}) {
    const group = new THREE.Group()
    for (const [mat, list] of this.bins) {
      const m = new THREE.Mesh(mergeGeometries(list), mat)
      const clear = mat.transparent && !mat.alphaTest
      m.castShadow = opt.cast !== false && !clear
      m.receiveShadow = opt.receive !== false
      group.add(m)
    }
    this.bins.clear()
    return group
  }
}

/** 带顶点颜色的合并几何，供实例化工件使用 */
export function mergeColored(items: { geo: THREE.BufferGeometry; color: number; pos?: V3; rot?: V3 }[]) {
  return mergeGeometries(items.map(({ geo, color, pos = [0, 0, 0], rot = [0, 0, 0] }) => {
    const g = geo.index ? geo.toNonIndexed() : geo.clone()
    g.applyMatrix4(new THREE.Matrix4().compose(new THREE.Vector3(...pos), new THREE.Quaternion().setFromEuler(new THREE.Euler(...rot)), new THREE.Vector3(1, 1, 1)))
    const c = new THREE.Color(color)
    const n = g.attributes.position.count
    const a = new Float32Array(n * 3)
    for (let i = 0; i < n; i++) c.toArray(a, i * 3)
    g.setAttribute('color', new THREE.BufferAttribute(a, 3))
    for (const k of Object.keys(g.attributes)) if (!['position', 'normal', 'color'].includes(k)) g.deleteAttribute(k)
    return g
  }))
}

/** 实例池：每帧按需写入变换矩阵 */
export class InstancePool {
  readonly mesh: THREE.InstancedMesh
  private n = 0
  private m = new THREE.Matrix4()

  constructor(geo: THREE.BufferGeometry, mat: THREE.Material, private cap: number) {
    this.mesh = new THREE.InstancedMesh(geo, mat, cap)
    this.mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage)
    this.mesh.castShadow = this.mesh.receiveShadow = true
    this.mesh.frustumCulled = false
    this.mesh.count = 0
  }

  begin() { this.n = 0 }

  put(x: number, y: number, z: number) {
    if (this.n < this.cap) this.mesh.setMatrixAt(this.n++, this.m.makeTranslation(x, y, z))
  }

  end() {
    this.mesh.count = this.n
    this.mesh.instanceMatrix.needsUpdate = true
  }
}
