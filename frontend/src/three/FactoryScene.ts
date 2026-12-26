import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { CSS2DObject, CSS2DRenderer } from 'three/addons/renderers/CSS2DRenderer.js'
import type { Config, DevState, Frame, Status } from '../types'
import { createBuilding, createProps } from './building'
import { InstancePool } from './builder'
import {
  AndonLight, BeltConveyor, CncModel, CraneModel, type Device, DispenserModel, FeederModel, ngStation, partGeometries, rackModel, rollerConveyor, Sensor,
  Screen, Stopper, toteGeometry, VisionModel,
} from './equipment'
import { createEnvironment, createMaterials } from './materials'
import { FloorReflection, PostPipeline } from './post'
import { RobotModel } from './robot'

export type ViewMode = 'free' | 'top' | 'follow'
export type FollowTarget = 'robot' | 'part' | 'crane' | 'cnc'
export type Quality = 'high' | 'medium' | 'low'

const FAST = 1000 / 60
const SAVING = 1000 / 30   // 手机上无人操作视角时的渲染间隔，降低发热与耗电
const HOME_POS = new THREE.Vector3(0.9, 6.6, 20.6)
const HOME_TARGET = new THREE.Vector3(1.7, 1.9, -0.6)
// 画面较窄（手机）时抬高并俯视，减少近处空地，让产线占满画面
const NARROW_POS = new THREE.Vector3(1.4, 9.6, 18.2)
const NARROW_TARGET = new THREE.Vector3(1.6, 0.5, -1.6)
const DELAY = 110         // 画面相对最新数据的插值延迟（毫秒）
const FRAME_MS = 50

const lerp = (a: number, b: number, k: number) => a + (b - a) * k

export class FactoryScene {
  onPick: (id: string | null) => void = () => {}
  onFps: (fps: number) => void = () => {}

  private renderer: THREE.WebGLRenderer
  private labels: CSS2DRenderer
  private scene = new THREE.Scene()
  private camera = new THREE.PerspectiveCamera(38, 1, 0.1, 120)
  private controls: OrbitControls
  private sun: THREE.DirectionalLight
  private devices = new Map<string, Device>()
  private tags = new Map<string, { obj: CSS2DObject; el: HTMLElement }>()
  private belts: Record<string, BeltConveyor> = {}
  private sensors: Record<string, Sensor> = {}
  private stops: Record<string, Stopper> = {}
  private feeder: FeederModel
  private cnc: CncModel
  private vision: VisionModel
  private robot: RobotModel
  private crane: CraneModel
  private dispenser: DispenserModel
  private andon: AndonLight[] = []
  private raw: InstancePool[]
  private fin: InstancePool[]
  private totes: InstancePool
  private held: THREE.Mesh[]
  private hmi = new Screen(0.42, 0.3)
  private safetyDoor = new THREE.Group()
  private cull: (p: THREE.Vector3, mirror?: boolean) => void
  private post: PostPipeline
  private refl: FloorReflection
  private usePost = true
  private selection: THREE.LineSegments
  private selectedId: string | null = null

  private frames: { t: number; f: Frame }[] = []
  private status: Status | null = null
  private mode: ViewMode = 'free'
  private follow: FollowTarget = 'robot'
  private followPos = new THREE.Vector3()
  private followId = -1
  private anim: { t: number; d: number; p0: THREE.Vector3; p1: THREE.Vector3; t0: THREE.Vector3; t1: THREE.Vector3 } | null = null
  private touching = 0      // 视角操作（含惯性）结束的时刻
  private raf = 0
  private last = 0
  private next = 0
  private fpsN = 0
  private fpsT = 0
  private ro: ResizeObserver
  private V = new THREE.Vector3()

  constructor(private host: HTMLElement, private cfg: Config, private phone = false) {
    const L = cfg.layout
    this.renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' })
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping
    this.renderer.toneMappingExposure = 1.0
    this.renderer.shadowMap.enabled = true
    this.renderer.shadowMap.type = THREE.PCFShadowMap
    host.appendChild(this.renderer.domElement)
    this.labels = new CSS2DRenderer()
    this.labels.domElement.className = 'labels-layer'
    host.appendChild(this.labels.domElement)

    this.scene.background = new THREE.Color(0x24292c)
    this.scene.environment = createEnvironment(this.renderer)
    this.scene.environmentIntensity = 0.55
    this.sun = new THREE.DirectionalLight(0xfff2e2, 2.5)
    this.sun.position.set(-7, 17, 11)
    this.sun.target.position.set(2, 0, -1)
    this.sun.castShadow = true
    const sc = this.sun.shadow.camera
    sc.left = -17; sc.right = 17; sc.top = 11; sc.bottom = -10; sc.near = 2; sc.far = 40
    this.sun.shadow.bias = -0.0003
    this.sun.shadow.normalBias = 0.025
    this.sun.shadow.radius = 3
    this.sun.shadow.mapSize.set(4096, 4096)
    this.scene.add(this.sun, this.sun.target, new THREE.HemisphereLight(0xdfe9f2, 0x4a4d4c, 0.55))

    const m = createMaterials()
    this.post = new PostPipeline(this.renderer)
    this.refl = new FloorReflection(this.renderer)
    this.refl.attach(m.floor, 0.55, 3)
    for (const f of [m.zone, m.walkway, m.lineYellow, m.lineWhite, m.hazard]) this.refl.attach(f, 0.9, 3)
    const hall = createBuilding(m, L)
    this.cull = hall.cull
    const props = createProps(m, L)
    this.scene.add(hall.root, props.root)

    const add = (d: Device) => {
      this.devices.set(d.group.userData.device, d)
      this.scene.add(d.group)
      return d
    }
    // 输送机与传感器
    for (const [name, range] of Object.entries(L.CONVEYORS)) {
      const c = new BeltConveyor(name.toLowerCase(), m, L, range)
      this.belts[name] = c
      add(c.dev)
    }
    const beltAt = (x: number) => {
      const n = Object.entries(L.CONVEYORS).find(([, r]) => x >= r[0] && x < r[1])![0]
      return this.belts[n].dev.group
    }
    for (const [name, x] of Object.entries(L.SENSORS)) this.sensors[name] = new Sensor(beltAt(x), m, x, L.BELT_Y + 0.07, 0)
    const half = L.PART_W / 2 + 0.02
    for (const [n, x] of [['ST1', L.ST1_X], ['ST2', L.CNC_X], ['ST3', L.VIS_X]] as const) this.stops[n] = new Stopper(beltAt(x), m, x + half, L.BELT_Y + 0.05, 0, 0.3)
    const end = new Stopper(beltAt(L.PICK_X), m, L.PICK_X + half, L.BELT_Y + 0.05, 0, 0.4)
    end.set(0)

    const geo = partGeometries()
    const toteGeo = toteGeometry(L.TOTE_L, L.TOTE_W, L.TOTE_H)
    this.raw = geo.raw.map((g) => new InstancePool(g, m.partRaw, 30))
    this.fin = geo.fin.map((g) => new InstancePool(g, m.part, 260))
    this.totes = new InstancePool(toteGeo, m.tote, 60)
    this.scene.add(...this.raw.map((p) => p.mesh), ...this.fin.map((p) => p.mesh), this.totes.mesh)
    this.held = geo.fin.map((g) => {
      const o = new THREE.Mesh(g, m.part)
      o.castShadow = true
      o.position.y = -L.PART_H / 2
      o.visible = false
      return o
    })

    this.feeder = new FeederModel(m, L, geo.raw); add(this.feeder.dev)
    this.cnc = new CncModel(m, L); add(this.cnc.dev)
    this.vision = new VisionModel(m, L); add(this.vision.dev)
    this.robot = new RobotModel(m, L); add(this.robot.dev)
    this.robot.tcp.add(...this.held)
    this.crane = new CraneModel(m, L); add(this.crane.dev)
    add(rackModel(m, L)); add(ngStation('rework', m, L)); add(ngStation('scrap', m, L))

    // 料箱线
    const tote: Device = { group: new THREE.Group(), label: new THREE.Vector3(7.4, 0.95, L.TOTE_Z) }
    tote.group.userData.device = 'tote'
    for (const r of Object.values(L.TC)) tote.group.add(rollerConveyor(m, 'x', r[0] + 0.01, r[1] - 0.01, L.TOTE_Z, L.TOTE_Y))
    this.dispenser = new DispenserModel(m, L, toteGeo)
    tote.group.add(this.dispenser.group)
    this.sensors.S7_TOTE_LOAD = new Sensor(tote.group, m, L.TOTE_LOAD_X, L.TOTE_Y + 0.1, L.TOTE_Z)
    this.sensors.S8_TOTE_IN = new Sensor(tote.group, m, L.TOTE_IN_X, L.TOTE_Y + 0.1, L.TOTE_Z)
    this.stops.ST4 = new Stopper(tote.group, m, L.TOTE_LOAD_X + L.TOTE_L / 2 + 0.03, L.TOTE_Y + 0.05, L.TOTE_Z, 0.3)
    add(tote)
    const out: Device = { group: new THREE.Group(), label: new THREE.Vector3(L.OUT_X, 1.25, L.OUT_Z1 - 0.8) }
    out.group.userData.device = 'outbound'
    out.group.add(rollerConveyor(m, 'z', L.OUT_Z0 - 0.42, L.OUT_Z1 + 0.42, L.OUT_X, L.TOTE_Y, 0.8))
    add(out)

    // 控制柜与塔灯
    const cab: Device = { group: new THREE.Group(), label: new THREE.Vector3(props.cabinet.x, 2.55, props.cabinet.z) }
    cab.group.userData.device = 'plc'
    const hit = new THREE.Mesh(new THREE.BoxGeometry(2.8, 2.1, 0.62), new THREE.MeshBasicMaterial({ visible: false }))
    hit.position.set(props.cabinet.x, 1.05, props.cabinet.z)
    this.hmi.mesh.position.set(props.cabinet.x, 1.62, props.cabinet.z + 0.327)
    cab.group.add(hit, this.hmi.mesh)
    this.andon.push(new AndonLight(cab.group, m, props.cabinet.x + 0.9, 2.1, props.cabinet.z))
    this.andon.push(new AndonLight(this.cnc.dev.group, m, L.CNC_X - 0.95, 2.45, 0.6))
    const post = new THREE.Group()
    this.andon.push(new AndonLight(post, m, 2.35, 1.72, 2.5))
    this.scene.add(post)
    add(cab)

    // 安全门：铰链位于围栏右侧
    const leaf = new THREE.Group()
    const frameMat = m.yellow
    for (const [w, h, x, y] of [[0.05, 1.65, -1.12, 0.9], [0.05, 1.65, 0, 0.9], [1.12, 0.05, -0.56, 1.7], [1.12, 0.05, -0.56, 0.12]]) {
      const b = new THREE.Mesh(new THREE.BoxGeometry(w, h, 0.05), frameMat)
      b.position.set(x, y, 0)
      b.castShadow = true
      leaf.add(b)
    }
    const pg = new THREE.PlaneGeometry(1.07, 1.55)
    const uv = pg.attributes.uv
    for (let i = 0; i < uv.count; i++) uv.setXY(i, (uv.getX(i) * 1.07) / 0.075, (uv.getY(i) * 1.55) / 0.075)
    const pm = new THREE.Mesh(pg, m.fence)
    pm.position.set(-0.56, 0.91, 0)
    leaf.add(pm)
    this.safetyDoor.add(leaf)
    this.safetyDoor.position.set(6.72, 0, 2.5)
    this.scene.add(this.safetyDoor)

    this.selection = new THREE.LineSegments(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({ color: 0x4fd0c2, depthTest: false, transparent: true }))
    this.selection.renderOrder = 10
    this.selection.visible = false
    this.scene.add(this.selection)
    this.createLabels()

    // 静态对象关闭自动矩阵更新
    this.scene.updateMatrixWorld(true)
    hall.root.traverse((o) => { o.matrixAutoUpdate = false })
    props.root.traverse((o) => { o.matrixAutoUpdate = false })

    const [pos, look] = this.home()
    this.camera.position.copy(pos)
    this.controls = new OrbitControls(this.camera, this.labels.domElement)
    this.controls.target.copy(look)
    this.controls.enableDamping = true
    this.controls.dampingFactor = 0.09
    this.controls.maxPolarAngle = Math.PI * 0.495
    this.controls.minDistance = 1.5
    this.controls.maxDistance = 42
    this.controls.addEventListener('start', () => { this.anim = null; this.touching = Infinity })
    this.controls.addEventListener('end', () => { this.touching = performance.now() + 600 })
    this.bindPicking()

    this.ro = new ResizeObserver(() => this.resize())
    this.ro.observe(host)
    this.resize()
    this.last = performance.now()
    this.loop(this.last)
  }

  // ---------------- 数据输入 ----------------
  pushFrame(f: Frame) {
    const now = performance.now()
    const prev = this.frames[this.frames.length - 1]
    // 以固定间隔重建时间轴，平滑网络抖动
    let t = prev ? prev.t + FRAME_MS + (now - prev.t - FRAME_MS) * 0.12 : now
    if (Math.abs(now - t) > 300) t = now
    this.frames.push({ t, f })
    if (this.frames.length > 12) this.frames.shift()
  }

  setStatus(s: Status, bits: (kind: 'DI' | 'DO', name: string) => boolean) {
    this.status = s
    for (const [n, sen] of Object.entries(this.sensors)) sen.set(bits('DI', n))
    for (const a of this.andon) a.set(bits('DO', 'LAMP_R'), bits('DO', 'LAMP_Y'), bits('DO', 'LAMP_G'))
    for (const [id, t] of this.tags) {
      const [state, text] = s.devices[id] ?? ['idle', '']
      t.el.dataset.state = state satisfies DevState
      ;(t.el.lastElementChild as HTMLElement).textContent = text
    }
    const c = s.devices.cnc
    this.cnc.display(['CNC-01 ' + (c?.[1] ?? ''), `主轴 ${s.ai.length ? Math.round(this.current?.cnc.rpm ?? 0) : 0} rpm`, `进度 ${Math.round(s.twin.progress * 100)} %`, `刀具 ${s.twin.tool} 件`])
    const y = s.kpi.yield_
    this.vision.screen.show(['VIS-01 ' + (s.devices.vision?.[1] ?? ''), `检测 ${s.kpi.total} 件`, `合格率 ${y == null ? '无数据' : (y > 1 ? y : y * 100).toFixed(1) + ' %'}`])
    this.hmi.show(['PLC ' + s.state_text, s.mode === 'auto' ? '自动模式' : '手动模式', `在制品 ${s.wip} 件`, `扫描 ${Math.round(s.sys.scan_us)} µs`])
  }

  private get current() { return this.frames[this.frames.length - 1]?.f }

  // ---------------- 视角 ----------------
  setView(mode: ViewMode) {
    this.mode = mode
    this.panOnly(mode === 'top')
    if (mode === 'free') this.flyTo(...this.home())
    else if (mode === 'top') {
      // 货架约 4.3 m 高，俯视时会因透视外扩，按货架顶面高度计算取景范围
      const tan = Math.tan((this.camera.fov * Math.PI) / 360)
      const fit = Math.max(4.3 + 15.4 / (tan * this.camera.aspect), 6 / tan)
      this.flyTo(new THREE.Vector3(2.3, fit, -0.79), new THREE.Vector3(2.3, 0, -0.8))
    } else this.setFollow(this.follow)
  }

  setFollow(t: FollowTarget) {
    this.follow = t
    this.followId = -1
    if (this.mode !== 'follow') return
    this.locate(this.followPos)
    const off = { robot: [-2.4, 1.9, 4.4], part: [0.8, 1.7, 3.6], crane: [2.6, 1.7, 6.2], cnc: [1.3, 1.1, 4.4] }[t]
    this.flyTo(this.followPos.clone().add(new THREE.Vector3(...(off as [number, number, number]))), this.followPos.clone())
  }

  focusDevice(id: string) {
    const d = this.devices.get(id)
    if (!d) return
    if (this.mode === 'follow') this.mode = 'free'
    const box = this.boxOf(d), c = box.getCenter(new THREE.Vector3()), r = Math.max(1.2, box.getSize(this.V).length() / 2)
    const dir = new THREE.Vector3(-0.25, 0.5, 1).normalize()
    this.panOnly(false)
    this.flyTo(c.clone().addScaledVector(dir, Math.min(20, r * 3)), c)
  }

  /** 俯视时左键与单指改为平移 */
  private panOnly(on: boolean) {
    this.controls.enableRotate = !on
    this.controls.mouseButtons.LEFT = on ? THREE.MOUSE.PAN : THREE.MOUSE.ROTATE
    this.controls.touches.ONE = on ? THREE.TOUCH.PAN : THREE.TOUCH.ROTATE
  }

  private flyTo(p: THREE.Vector3, t: THREE.Vector3) {
    this.anim = { t: 0, d: 0.9, p0: this.camera.position.clone(), p1: p.clone(), t0: this.controls.target.clone(), t1: t.clone() }
  }

  /** 跟随目标的实时世界坐标 */
  private locate(out: THREE.Vector3) {
    const f = this.current
    if (this.follow === 'robot') this.robot.tcp.getWorldPosition(out)
    else if (this.follow === 'cnc') out.set(this.cfg.layout.CNC_X, 1.25, 0)
    else if (this.follow === 'crane' && f) out.set(f.crane[0], f.crane[1] + 0.4, this.cfg.layout.AISLE_Z)
    else if (f) {
      const p = f.parts.find((q) => q[0] === this.followId)
      if (p) out.set(p[2], p[3], p[4])
      else if (f.held && f.held[0] === this.followId) this.robot.tcp.getWorldPosition(out)
      else if (f.parts.length) {            // 当前工件已入箱：换到最上游的新工件
        const n = f.parts[f.parts.length - 1]
        this.followId = n[0]
        out.set(n[2], n[3], n[4])
      }
    }
    return out
  }

  // ---------------- 显示选项 ----------------
  setLabels(on: boolean) { this.labels.domElement.classList.toggle('hidden', !on) }

  setQuality(q: Quality) {
    // 高：遮蔽 + 地坪反射；中：遮蔽；低：直接渲染
    this.usePost = q !== 'low'
    this.refl.enabled = q === 'high'
    const ratio = this.phone ? { high: 2, medium: 1.6, low: 1.2 } : { high: 2, medium: 1.25, low: 0.8 }
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, ratio[q]))
    const size = { high: 4096, medium: 2048, low: 1024 }[q]
    this.sun.castShadow = q !== 'low'
    if (this.sun.shadow.mapSize.x !== size) {
      this.sun.shadow.mapSize.set(size, size)
      this.sun.shadow.map?.dispose()
      this.sun.shadow.map = null as never
    }
    this.resize()
  }

  select(id: string | null) {
    this.selectedId = id
    for (const [k, t] of this.tags) t.el.classList.toggle('sel', k === id)
    const d = id ? this.devices.get(id) : null
    this.selection.visible = !!d
    if (d) this.updateSelection(d)
  }

  private boxOf(d: Device) {
    const id = d.group.userData.device
    if (id === 'crane') return new THREE.Box3().setFromObject(d.group.children[1])
    return new THREE.Box3().setFromObject(d.group)
  }

  /** 选中框：仅绘制包围盒八个角 */
  private updateSelection(d: Device) {
    const b = this.boxOf(d).expandByScalar(0.05), pts: number[] = [], s = b.getSize(new THREE.Vector3())
    const k = Math.min(0.35, Math.min(s.x, s.y, s.z) * 0.35)
    for (const x of [0, 1]) for (const y of [0, 1]) for (const z of [0, 1]) {
      const c = [x ? b.max.x : b.min.x, y ? b.max.y : b.min.y, z ? b.max.z : b.min.z]
      ;[x, y, z].forEach((v, i) => {
        const e = [...c]
        e[i] += v ? -k : k
        pts.push(...c, ...e)
      })
    }
    this.selection.geometry.setAttribute('position', new THREE.Float32BufferAttribute(pts, 3))
    this.selection.geometry.computeBoundingSphere()
  }

  private createLabels() {
    const names = new Map(this.cfg.devices.map((d) => [d.id, d.name]))
    for (const [id, d] of this.devices) {
      if (id.startsWith('cv')) continue
      const el = document.createElement('div')
      el.className = 'tag3d'
      el.dataset.state = 'idle'
      el.innerHTML = `<i></i><b>${names.get(id) ?? id}</b><span></span>`
      el.addEventListener('pointerdown', (e) => e.stopPropagation())
      el.addEventListener('click', () => this.onPick(id))
      const obj = new CSS2DObject(el)
      obj.position.copy(d.label)
      obj.center.set(0.5, 1)
      this.scene.add(obj)
      this.tags.set(id, { obj, el })
    }
  }

  private bindPicking() {
    const el = this.labels.domElement, ray = new THREE.Raycaster(), p = new THREE.Vector2()
    let down = { x: 0, y: 0, multi: false }
    // 第二根手指落下即为缩放或平移手势，不再当作点选
    el.addEventListener('pointerdown', (e) => { if (e.isPrimary) down = { x: e.clientX, y: e.clientY, multi: false }; else down.multi = true })
    el.addEventListener('pointerup', (e) => {
      if (down.multi || !e.isPrimary || e.button !== 0 || Math.hypot(e.clientX - down.x, e.clientY - down.y) > (e.pointerType === 'mouse' ? 4 : 12)) return
      const r = el.getBoundingClientRect()
      p.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1)
      ray.setFromCamera(p, this.camera)
      const hit = ray.intersectObjects([...this.devices.values()].map((d) => d.group), true)[0]
      let o: THREE.Object3D | null = hit?.object ?? null
      while (o && !o.userData.device) o = o.parent
      this.onPick(o ? o.userData.device : null)
    })
  }

  private home(): [THREE.Vector3, THREE.Vector3] {
    return this.host.clientWidth / Math.max(1, this.host.clientHeight) < 1.5 ? [NARROW_POS, NARROW_TARGET] : [HOME_POS, HOME_TARGET]
  }

  private resize() {
    const w = this.host.clientWidth, h = this.host.clientHeight
    if (!w || !h) return
    this.renderer.setSize(w, h)
    this.labels.setSize(w, h)
    const px = this.renderer.getDrawingBufferSize(new THREE.Vector2())
    this.post.setSize(px.x, px.y)
    this.refl.setSize(px.x, px.y)
    this.camera.aspect = w / h
    // 窄视口下加大视场角，保证整条产线可见
    this.camera.fov = w / h < 1.95 ? 38 * Math.min(1.7, 1.95 / (w / h)) : 38
    this.camera.updateProjectionMatrix()
  }

  // ---------------- 渲染循环 ----------------
  private loop = (now: number) => {
    this.raf = requestAnimationFrame(this.loop)
    // 限制帧率：高刷新率屏幕上继续提高没有收益，只会让显卡满载发热
    if (now < this.next - 1) return
    this.next = Math.max(this.next + (this.phone && !this.anim && now > this.touching ? SAVING : FAST), now)
    const dt = Math.min(0.1, (now - this.last) / 1000)
    this.last = now
    this.update(now, dt)
    this.draw()
    this.labels.render(this.scene, this.camera)
    this.fpsN++
    if (now - this.fpsT > 1000) {
      this.onFps((this.fpsN * 1000) / (now - this.fpsT))
      this.fpsN = 0
      this.fpsT = now
    }
  }

  private draw() {
    this.camera.updateMatrixWorld()
    if (this.refl.enabled) {
      const sel = this.selection.visible
      this.selection.visible = false
      this.cull(this.camera.position, true)
      this.refl.render(this.scene, this.camera)
      this.cull(this.camera.position)
      this.selection.visible = sel
      this.renderer.shadowMap.autoUpdate = false        // 同一帧内阴影贴图只计算一次
    }
    if (this.usePost) this.post.render(this.scene, this.camera)
    else this.renderer.render(this.scene, this.camera)
    this.renderer.shadowMap.autoUpdate = true
  }

  private update(now: number, dt: number) {
    this.applyFrame(now - DELAY)
    const f = this.current
    if (f) this.cnc.spin((Math.min(f.cnc.rpm, 900) / 60) * Math.PI * 2 * dt)
    if (this.anim) {
      const a = this.anim
      a.t = Math.min(1, a.t + dt / a.d)
      const e = a.t * a.t * (3 - 2 * a.t)
      this.camera.position.lerpVectors(a.p0, a.p1, e)
      this.controls.target.lerpVectors(a.t0, a.t1, e)
      if (a.t >= 1) {
        this.anim = null
        if (this.mode === 'follow') this.locate(this.followPos)
      }
    } else if (this.mode === 'follow') {
      const p = this.locate(this.V), k = 1 - Math.exp(-dt * 6)
      const dx = (p.x - this.followPos.x) * k, dy = (p.y - this.followPos.y) * k, dz = (p.z - this.followPos.z) * k
      this.followPos.x += dx; this.followPos.y += dy; this.followPos.z += dz
      this.camera.position.x += dx; this.camera.position.y += dy; this.camera.position.z += dz
      this.controls.target.x += dx; this.controls.target.y += dy; this.controls.target.z += dz
    }
    this.controls.update()
    this.cull(this.camera.position)
    const crane = this.tags.get('crane')
    if (crane) crane.obj.position.copy(this.devices.get('crane')!.label)
    if (this.selectedId === 'crane' || this.selectedId === 'robot') this.updateSelection(this.devices.get(this.selectedId)!)
  }

  /** 按播放时刻在相邻两帧之间插值，驱动全部运动部件 */
  private applyFrame(t: number) {
    const q = this.frames
    if (!q.length) return
    let i = q.length - 1
    while (i > 0 && q[i].t > t) i--
    const A = q[i], B = q[Math.min(i + 1, q.length - 1)]
    const k = B.t > A.t ? Math.max(0, Math.min(1, (t - A.t) / (B.t - A.t))) : 1
    const a = A.f, b = B.f, L = this.cfg.layout, near = k < 0.5 ? a : b

    for (const [n, c] of Object.entries(this.belts)) {
      const d = b.belts[n] - a.belts[n]
      c.set(Math.abs(d) > 100 ? b.belts[n] : a.belts[n] + d * k)
    }
    for (const [n, s] of Object.entries(this.stops)) s.set(lerp(a.stops[n], b.stops[n], k))
    this.feeder.set(lerp(a.feeder, b.feeder, k), near.mag, near.blank)
    this.cnc.set(lerp(a.cnc.door, b.cnc.door, k), lerp(a.cnc.clamp, b.cnc.clamp, k), lerp(a.cnc.z, b.cnc.z, k), near.cnc.cut)
    this.vision.set(this.outLight(), near.cam, t / 1000, L.VIS_X)
    this.robot.set(a.robot.map((v, j) => lerp(v, b.robot[j], k)), lerp(a.grip, b.grip, k))
    this.crane.set(lerp(a.crane[0], b.crane[0], k), lerp(a.crane[1], b.crane[1], k), lerp(a.crane[2], b.crane[2], k))
    this.dispenser.set(near.stock, b.disp >= a.disp ? lerp(a.disp, b.disp, k) : near.disp)
    this.held.forEach((o, j) => { o.visible = !!near.held && near.held[1] === j + 1 })
    const open = this.safetyDoor.rotation.y, want = near.door ? 0 : 1.25
    this.safetyDoor.rotation.y = open + (want - open) * 0.12

    for (const p of this.raw) p.begin()
    for (const p of this.fin) p.begin()
    this.totes.begin()
    const pa = new Map(a.parts.map((p) => [p[0], p]))
    for (const p of near.parts) {
      const o = pa.get(p[0]) ?? p, e = near === a ? b.parts.find((x) => x[0] === p[0]) ?? p : p
      const pool = (p[5] >= 0.5 ? this.fin : this.raw)[p[1] - 1]
      pool?.put(lerp(o[2], e[2], k), lerp(o[3], e[3], k), lerp(o[4], e[4], k))
    }
    const inTote = (x: number, y: number, z: number, slots: number[]) => {
      this.totes.put(x, y, z)
      slots.forEach((s, j) => { if (s) this.fin[s - 1]?.put(x + L.TOTE_SLOTS[j][0], y + L.TOTE_FLOOR, z + L.TOTE_SLOTS[j][1]) })
    }
    const ta = new Map(a.totes.map((p) => [p[0], p])), tb = new Map(b.totes.map((p) => [p[0], p]))
    for (const p of near.totes) {
      const o = ta.get(p[0]) ?? p, e = tb.get(p[0]) ?? p
      inTote(lerp(o[1], e[1], k), lerp(o[2], e[2], k), lerp(o[3], e[3], k), p[4])
    }
    for (const [c, l, prod, qty] of near.rack)
      inTote(L.RACK_X0 + (c - 1) * L.RACK_PITCH_X, L.RACK_Y0 + (l - 1) * L.RACK_PITCH_Y, L.RACK_Z, [0, 1, 2, 3].map((j) => (j < qty ? prod : 0)))
    near.boxes.forEach((list, bi) => list.forEach((prod, n) => {
      const [ox, oz] = [[-0.15, -0.15], [0.15, -0.15], [-0.15, 0.15], [0.15, 0.15]][n % 4]
      this.fin[prod - 1]?.put((bi ? L.SCRAP_X : L.REWORK_X) + ox, L.NG_BOX_Y + 0.01 + Math.floor(n / 4) * L.PART_H, L.NG_Z + oz)
    }))
    for (const p of this.raw) p.end()
    for (const p of this.fin) p.end()
    this.totes.end()
  }

  private outLight() {
    const s = this.status
    if (!s) return false
    const i = this.cfg.tags.filter((t) => t.kind === 'DO').findIndex((t) => t.name === 'CAM_LIGHT')
    return !!s.do[i]
  }

  dispose() {
    cancelAnimationFrame(this.raf)
    this.ro.disconnect()
    this.controls.dispose()
    this.post.dispose()
    this.refl.dispose()
    this.renderer.dispose()
    this.host.replaceChildren()
  }
}
