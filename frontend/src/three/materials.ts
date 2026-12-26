import * as THREE from 'three'

/** 固定种子的伪随机，仅用于生成材质纹理的颗粒，与仿真数据无关。 */
function prng(seed: number) {
  return () => {
    seed = (seed * 1664525 + 1013904223) >>> 0
    return seed / 4294967296
  }
}

function canvas(w: number, h: number, draw: (g: CanvasRenderingContext2D, rnd: () => number) => void, seed = 7) {
  const c = document.createElement('canvas')
  c.width = w
  c.height = h
  draw(c.getContext('2d')!, prng(seed))
  return c
}

export function texture(c: HTMLCanvasElement, opt: { srgb?: boolean; repeat?: [number, number] } = {}) {
  const t = new THREE.CanvasTexture(c)
  t.wrapS = t.wrapT = THREE.RepeatWrapping
  if (opt.srgb !== false) t.colorSpace = THREE.SRGBColorSpace
  if (opt.repeat) t.repeat.set(...opt.repeat)
  t.anisotropy = 8
  return t
}

function speckle(g: CanvasRenderingContext2D, rnd: () => number, n: number, w: number, h: number, a: number, dark = 0, light = 255) {
  for (let i = 0; i < n; i++) {
    const v = rnd() > 0.5 ? light : dark
    g.fillStyle = `rgba(${v},${v},${v},${rnd() * a})`
    const s = 0.6 + rnd() * 1.6
    g.fillRect(rnd() * w, rnd() * h, s, s)
  }
}

function blotches(g: CanvasRenderingContext2D, rnd: () => number, n: number, w: number, h: number, a: number) {
  for (let i = 0; i < n; i++) {
    const r = 40 + rnd() * 190
    const x = rnd() * w, y = rnd() * h
    const v = rnd() > 0.55 ? 255 : 0
    for (const dx of [-w, 0, w]) for (const dy of [-h, 0, h]) {
      const gr = g.createRadialGradient(x + dx, y + dy, 0, x + dx, y + dy, r)
      gr.addColorStop(0, `rgba(${v},${v},${v},${a * rnd()})`)
      gr.addColorStop(1, `rgba(${v},${v},${v},0)`)
      g.fillStyle = gr
      g.fillRect(x + dx - r, y + dy - r, 2 * r, 2 * r)
    }
  }
}

const std = (color: number, roughness: number, metalness = 0, extra: THREE.MeshStandardMaterialParameters = {}) =>
  new THREE.MeshStandardMaterial({ color, roughness, metalness, ...extra })

export function createMaterials() {
  // 混凝土地坪：底色、斑驳与切缝
  const floorColor = texture(canvas(1024, 1024, (g, r) => {
    g.fillStyle = '#7e8283'
    g.fillRect(0, 0, 1024, 1024)
    blotches(g, r, 60, 1024, 1024, 0.035)
    speckle(g, r, 42000, 1024, 1024, 0.1)
    g.strokeStyle = 'rgba(30,32,34,.55)'
    g.lineWidth = 2
    g.strokeRect(0, 0, 1024, 1024)
  }, 11), { repeat: [8, 7] })
  const floorRough = texture(canvas(512, 512, (g, r) => {
    g.fillStyle = '#8a8a8a'
    g.fillRect(0, 0, 512, 512)
    blotches(g, r, 60, 512, 512, 0.28)
    speckle(g, r, 5000, 512, 512, 0.12)
  }, 5), { srgb: false, repeat: [5, 4] })

  // 高窗外的天空与远处建筑轮廓，玻璃按灯具同样的自发光方式表现室外亮度
  const sky = texture(canvas(1024, 128, (g, r) => {
    const gr = g.createLinearGradient(0, 0, 0, 128)
    gr.addColorStop(0, '#8fa9ba')
    gr.addColorStop(0.7, '#c3cfd3')
    gr.addColorStop(1, '#cdd2d0')
    g.fillStyle = gr
    g.fillRect(0, 0, 1024, 128)
    for (let x = 0; x < 1024;) {
      const bw = 30 + r() * 90, bh = 10 + r() * 34
      g.fillStyle = r() > 0.5 ? '#8d9a9f' : '#9aa6a9'
      g.fillRect(x, 128 - bh, bw, bh)
      x += bw + r() * 26
    }
  }, 21))

  const ribs = texture(canvas(256, 8, (g) => {
    for (let x = 0; x < 256; x++) {
      const p = (x % 64) / 64
      const v = p < 0.12 ? p / 0.12 : p < 0.5 ? 1 : p < 0.62 ? 1 - (p - 0.5) / 0.12 : 0
      const k = Math.round(v * 255)
      g.fillStyle = `rgb(${k},${k},${k})`
      g.fillRect(x, 0, 1, 8)
    }
  }), { srgb: false })

  const hazard = texture(canvas(128, 128, (g) => {
    g.fillStyle = '#d6a51f'
    g.fillRect(0, 0, 128, 128)
    g.fillStyle = '#1d1e1f'
    for (const o of [-128, 0, 128]) {
      g.beginPath()
      g.moveTo(o, 128); g.lineTo(o + 64, 128); g.lineTo(o + 192, 0); g.lineTo(o + 128, 0)
      g.fill()
    }
  }))

  const mesh = texture(canvas(128, 128, (g) => {
    g.clearRect(0, 0, 128, 128)
    g.strokeStyle = '#ffffff'
    g.lineWidth = 7
    g.strokeRect(0, 0, 128, 128)
  }))

  return {
    floor: std(0xffffff, 1, 0, { map: floorColor, roughnessMap: floorRough }),
    zone: std(0x4b5a5e, 0.62, 0, { polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1 }),
    walkway: std(0x44685f, 0.6, 0, { polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1 }),
    lineYellow: std(0xd2a326, 0.6, 0, { polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }),
    lineWhite: std(0xc9cdcd, 0.6, 0, { polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }),
    hazard: std(0xffffff, 0.6, 0, { map: hazard, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }),
    wall: std(0x9aa3a6, 0.6, 0.15, { bumpMap: ribs, bumpScale: 2 }),
    wallLow: std(0x5a686d, 0.8),
    glassWin: std(0x20282c, 0.12, 0, { emissive: 0xffffff, emissiveMap: sky, emissiveIntensity: 0.62 }),
    structure: std(0x4d5a61, 0.55, 0.35),
    roof: std(0x6d7578, 0.8, 0.2, { bumpMap: ribs, bumpScale: 3 }),
    steel: std(0xa9b0b3, 0.38, 0.85),
    aluminium: std(0xc3c8ca, 0.42, 0.75),
    chrome: std(0xdadedf, 0.16, 1),
    dark: std(0x2b2f32, 0.6, 0.3),
    black: std(0x17191b, 0.7, 0.05),
    rubber: std(0x222426, 0.92),
    white: std(0xd9dddc, 0.42, 0.12),
    grey: std(0x81898c, 0.5, 0.25),
    teal: std(0x1f8278, 0.45, 0.12),
    orange: new THREE.MeshPhysicalMaterial({ color: 0xd25a16, roughness: 0.42, metalness: 0.08, clearcoat: 0.45, clearcoatRoughness: 0.3 }),
    yellow: std(0xd6a620, 0.5, 0.1),
    red: std(0xb23a2d, 0.5, 0.05),
    rackBlue: std(0x34566e, 0.5, 0.3),
    rackBeam: std(0xc2642a, 0.5, 0.25),
    wood: std(0x9a7a52, 0.9),
    copper: std(0xa8683c, 0.35, 0.9),
    lamp: std(0xffffff, 0.4, 0, { emissive: 0xf4f7ff, emissiveIntensity: 3.2 }),
    glass: new THREE.MeshPhysicalMaterial({ color: 0x9fb8bd, roughness: 0.06, metalness: 0, transparent: true, opacity: 0.2, depthWrite: false }),
    fence: std(0x6f777a, 0.6, 0.4, { map: mesh, transparent: true, depthWrite: false, side: THREE.DoubleSide }),
    part: std(0xffffff, 0.34, 0.85, { vertexColors: true }),
    partRaw: std(0xffffff, 0.82, 0.35, { vertexColors: true }),
    tote: std(0x2c6f86, 0.62, 0, { side: THREE.DoubleSide }),
    toteRework: std(0xc99a22, 0.62, 0, { side: THREE.DoubleSide }),
    toteScrap: std(0xa8392c, 0.62, 0, { side: THREE.DoubleSide }),
  }
}
export type Materials = ReturnType<typeof createMaterials>

/** 皮带纹理：细横纹与接头标记，位移由后端皮带行程驱动。 */
export function beltTexture(length: number) {
  const t = texture(canvas(128, 512, (g, r) => {
    g.fillStyle = '#2a2d2f'
    g.fillRect(0, 0, 128, 512)
    speckle(g, r, 2600, 128, 512, 0.08)
    g.fillStyle = 'rgba(255,255,255,.05)'
    for (let y = 0; y < 512; y += 16) g.fillRect(0, y, 128, 3)
    g.fillStyle = 'rgba(190,200,200,.32)'
    g.fillRect(0, 0, 128, 5)
  }, 3))
  t.repeat.set(1, length)
  return t
}

export function textTexture(lines: string[], w = 512, h = 128, bg = '#1f2427', fg = '#dfe5e6', size = 54) {
  return texture(canvas(w, h, (g) => {
    g.fillStyle = bg
    g.fillRect(0, 0, w, h)
    g.fillStyle = fg
    g.textAlign = 'center'
    g.textBaseline = 'middle'
    g.font = `600 ${size}px "Microsoft YaHei","PingFang SC","WenQuanYi Zen Hei",sans-serif`
    lines.forEach((s, i) => g.fillText(s, w / 2, (h * (i + 1)) / (lines.length + 1)))
  }))
}

/** 柔和接地阴影贴图，用于弥补环境光遮蔽。 */
export function contactShadowTexture() {
  return texture(canvas(128, 128, (g) => {
    g.filter = 'blur(12px)'
    g.fillStyle = 'rgba(0,0,0,.85)'
    g.fillRect(26, 26, 76, 76)
  }))
}

/** 地面照度分布：灯具正下方明亮，灯距之间与墙脚渐暗。lamps 为归一化坐标，w、d 为地面米数。 */
export function floorShadeTexture(w: number, d: number, lamps: [number, number][]) {
  const k = 28
  const t = texture(canvas(Math.round(w * k), Math.round(d * k), (g) => {
    const W = w * k, D = d * k
    g.fillStyle = 'rgba(6,9,11,.34)'
    g.fillRect(0, 0, W, D)
    g.globalCompositeOperation = 'destination-out'
    for (const [u, v] of lamps) {
      const r = 5.2 * k
      const gr = g.createRadialGradient(u * W, v * D, 0, u * W, v * D, r)
      gr.addColorStop(0, 'rgba(0,0,0,.78)')
      gr.addColorStop(0.45, 'rgba(0,0,0,.46)')
      gr.addColorStop(1, 'rgba(0,0,0,0)')
      g.fillStyle = gr
      g.fillRect(u * W - r, v * D - r, 2 * r, 2 * r)
    }
    g.globalCompositeOperation = 'source-over'
    for (const [x0, y0, x1, y1] of [[0, 0, 0, 1.6 * k], [0, D, 0, D - 1.6 * k], [0, 0, 1.6 * k, 0], [W, 0, W - 1.6 * k, 0]]) {
      const gr = g.createLinearGradient(x0, y0, x1, y1)
      gr.addColorStop(0, 'rgba(4,6,8,.5)')
      gr.addColorStop(1, 'rgba(4,6,8,0)')
      g.fillStyle = gr
      g.fillRect(0, 0, W, D)
    }
  }))
  t.wrapS = t.wrapT = THREE.ClampToEdgeWrapping
  return t
}

/** 环境光照：由灯带与墙面构成的室内环境，生成 PMREM 反射贴图。 */
export function createEnvironment(renderer: THREE.WebGLRenderer) {
  const s = new THREE.Scene()
  const box = new THREE.Mesh(new THREE.BoxGeometry(30, 10, 20), new THREE.MeshBasicMaterial({ color: 0x4c5356, side: THREE.BackSide }))
  s.add(box)
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(30, 20), new THREE.MeshBasicMaterial({ color: 0x35393b }))
  floor.rotation.x = -Math.PI / 2
  floor.position.y = -4.9
  s.add(floor)
  const lamp = new THREE.MeshBasicMaterial({ color: new THREE.Color(9, 9.2, 9.6) })
  for (let x = -12; x <= 12; x += 6) for (const z of [-5, 0, 5]) {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(3.4, 0.7), lamp)
    m.rotation.x = Math.PI / 2
    m.position.set(x, 4.8, z)
    s.add(m)
  }
  const win = new THREE.Mesh(new THREE.PlaneGeometry(28, 2), new THREE.MeshBasicMaterial({ color: new THREE.Color(1.8, 2.1, 2.4) }))
  win.position.set(0, 2.5, -9.9)
  s.add(win)
  const gen = new THREE.PMREMGenerator(renderer)
  const env = gen.fromScene(s, 0.03).texture
  gen.dispose()
  return env
}
