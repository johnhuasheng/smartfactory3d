import * as THREE from 'three'

const VERT = /* glsl */ `
varying vec2 vUv;
void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`

/** 由深度重建观察空间位置，供遮蔽与模糊共用 */
const DEPTH = /* glsl */ `
uniform sampler2D tDepth;
uniform mat4 invProj;
uniform vec2 clip;          // near, far
varying vec2 vUv;
float viewZ(vec2 uv) {
  float d = texture2D(tDepth, uv).x;
  return clip.x * clip.y / ((clip.y - clip.x) * d - clip.y);
}
vec3 viewPos(vec2 uv) {
  float z = viewZ(uv);
  vec4 p = invProj * vec4(uv * 2.0 - 1.0, 0.0, 1.0);
  return p.xyz / p.z * z;
}`

const AO_FRAG = /* glsl */ `
${DEPTH}
uniform vec2 texel;
uniform float projY;        // 1 米在 1 米远处占画面高度的比例
uniform float radius;
const int N = 14;
void main() {
  vec3 p = viewPos(vUv);
  if (-p.z > clip.y * 0.95) { gl_FragColor = vec4(1.0); return; }
  // 在左右、上下两侧各取深度更接近的一侧求法线，避免轮廓处误判
  vec3 l = viewPos(vUv - vec2(texel.x, 0.0)), r = viewPos(vUv + vec2(texel.x, 0.0));
  vec3 d = viewPos(vUv - vec2(0.0, texel.y)), u = viewPos(vUv + vec2(0.0, texel.y));
  vec3 dx = abs(l.z - p.z) < abs(r.z - p.z) ? p - l : r - p;
  vec3 dy = abs(d.z - p.z) < abs(u.z - p.z) ? p - d : u - p;
  vec3 n = normalize(cross(dx, dy));

  float aspect = texel.x / texel.y;
  float rs = clamp(radius * projY / -p.z, 4.0 * texel.y, 0.22);
  float phi = 6.2831853 * fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
  float occ = 0.0;
  for (int i = 0; i < N; i++) {
    float t = (float(i) + 0.5) / float(N), a = phi + t * 6.2831853 * 5.0;
    vec2 q = vUv + vec2(cos(a) * aspect, sin(a)) * rs * t;
    vec3 v = viewPos(clamp(q, vec2(0.0), vec2(1.0))) - p;
    float vv = dot(v, v), vn = dot(v, n) - 0.004 * -p.z;
    float f = max(radius * radius - vv, 0.0) / (radius * radius);
    occ += f * f * max(vn / sqrt(vv + 1e-4), 0.0);
  }
  gl_FragColor = vec4(vec3(clamp(1.0 - occ * 2.6 / float(N), 0.0, 1.0)), 1.0);
}`

/** 4×4 盒式模糊，正好消去采样旋转的网点；深度差较大的像素不参与 */
const BLUR_FRAG = /* glsl */ `
${DEPTH}
uniform sampler2D tAO;
uniform vec2 texel;
void main() {
  float z = viewZ(vUv), s = 0.0, w = 0.0;
  for (int i = 0; i < 4; i++) for (int j = 0; j < 4; j++) {
    vec2 q = vUv + (vec2(float(i), float(j)) - 1.5) * texel;
    float k = 1.0 / (0.02 + abs(viewZ(q) - z) / max(0.3, -z * 0.05));
    s += texture2D(tAO, q).r * k; w += k;
  }
  gl_FragColor = vec4(vec3(s / w), 1.0);
}`

const OUT_FRAG = /* glsl */ `
uniform sampler2D tColor;
uniform sampler2D tAO;
uniform float strength;
varying vec2 vUv;
void main() {
  vec4 c = texture2D(tColor, vUv);
  float ao = mix(1.0, texture2D(tAO, vUv).r, strength);
  // 高亮的灯具与窗面不受遮蔽影响
  ao = mix(ao, 1.0, smoothstep(1.0, 2.5, max(c.r, max(c.g, c.b))));
  gl_FragColor = vec4(c.rgb * ao, 1.0);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`

/** 后期处理：多重采样场景缓冲 → 半分辨率环境光遮蔽 → 合成与色调映射 */
export class PostPipeline {
  private color: THREE.WebGLRenderTarget
  private ao: THREE.WebGLRenderTarget
  private blur: THREE.WebGLRenderTarget
  private quad: THREE.Mesh
  private stage = new THREE.Scene()
  private cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1)
  private mAO: THREE.ShaderMaterial
  private mBlur: THREE.ShaderMaterial
  private mOut: THREE.ShaderMaterial

  constructor(private renderer: THREE.WebGLRenderer) {
    this.color = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, samples: 4 })
    this.color.depthTexture = new THREE.DepthTexture(1, 1, THREE.UnsignedIntType)
    const small = { type: THREE.UnsignedByteType, depthBuffer: false, format: THREE.RedFormat }
    this.ao = new THREE.WebGLRenderTarget(1, 1, small)
    this.blur = new THREE.WebGLRenderTarget(1, 1, small)
    const mat = (fragmentShader: string, uniforms: Record<string, unknown>) =>
      new THREE.ShaderMaterial({
        vertexShader: VERT, fragmentShader, depthTest: false, depthWrite: false,
        uniforms: Object.fromEntries(Object.entries(uniforms).map(([k, value]) => [k, { value }])),
      })
    const shared = () => ({ tDepth: this.color.depthTexture, invProj: new THREE.Matrix4(), clip: new THREE.Vector2(), texel: new THREE.Vector2() })
    this.mAO = mat(AO_FRAG, { ...shared(), projY: 1, radius: 0.75 })
    this.mBlur = mat(BLUR_FRAG, { ...shared(), tAO: this.ao.texture })
    this.mOut = mat(OUT_FRAG, { tColor: this.color.texture, tAO: this.blur.texture, strength: 0.85 })
    this.quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), this.mAO)
    this.quad.frustumCulled = false
    this.stage.add(this.quad)
  }

  setSize(w: number, h: number) {
    const hw = Math.max(1, w >> 1), hh = Math.max(1, h >> 1)
    this.color.setSize(w, h)
    this.ao.setSize(hw, hh)
    this.blur.setSize(hw, hh)
    for (const m of [this.mAO, this.mBlur]) m.uniforms.texel.value.set(1 / hw, 1 / hh)
  }

  private pass(m: THREE.ShaderMaterial, target: THREE.WebGLRenderTarget | null) {
    this.quad.material = m
    this.renderer.setRenderTarget(target)
    this.renderer.render(this.stage, this.cam)
  }

  render(scene: THREE.Scene, camera: THREE.PerspectiveCamera) {
    this.renderer.setRenderTarget(this.color)
    this.renderer.render(scene, camera)
    for (const m of [this.mAO, this.mBlur]) {
      m.uniforms.invProj.value.copy(camera.projectionMatrixInverse)
      m.uniforms.clip.value.set(camera.near, camera.far)
    }
    this.mAO.uniforms.projY.value = camera.projectionMatrix.elements[5] / 2
    this.pass(this.mAO, this.ao)
    this.pass(this.mBlur, this.blur)
    this.pass(this.mOut, null)
  }

  dispose() {
    this.color.depthTexture?.dispose()
    for (const o of [this.color, this.ao, this.blur, this.mAO, this.mBlur, this.mOut, this.quad.geometry]) o.dispose()
  }
}

/** 地坪反射：以地面为镜面渲染一次场景，地面材质按粗糙度取模糊层级并按视角混合 */
export class FloorReflection {
  readonly uniforms = {
    reflMap: { value: null as THREE.Texture | null },
    reflMatrix: { value: new THREE.Matrix4() },
    reflOn: { value: 0 },
  }
  private target: THREE.WebGLRenderTarget
  private cam = new THREE.PerspectiveCamera()

  constructor(private renderer: THREE.WebGLRenderer) {
    this.target = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter })
    this.uniforms.reflMap.value = this.target.texture
  }

  set enabled(on: boolean) { this.uniforms.reflOn.value = on ? 1 : 0 }
  get enabled() { return this.uniforms.reflOn.value > 0 }

  /** 让材质接收地面反射；gain 为反射强度，lod 为模糊层级 */
  attach(mat: THREE.Material, gain: number, lod: number) {
    mat.onBeforeCompile = (s) => {
      Object.assign(s.uniforms, this.uniforms)
      s.vertexShader = s.vertexShader
        .replace('#include <common>', '#include <common>\nuniform mat4 reflMatrix;\nvarying vec4 vRefl;')
        .replace('#include <project_vertex>', '#include <project_vertex>\nvRefl = reflMatrix * modelMatrix * vec4(transformed, 1.0);')
      s.fragmentShader = s.fragmentShader
        .replace('#include <common>', '#include <common>\nuniform sampler2D reflMap;\nuniform float reflOn;\nvarying vec4 vRefl;')
        .replace('#include <opaque_fragment>', /* glsl */ `
          if (reflOn > 0.0) {
            vec2 ruv = vRefl.xy / vRefl.w, px = ${(2 ** lod).toFixed(1)} / vec2(textureSize(reflMap, 0));
            vec3 rc = textureLod(reflMap, ruv, ${lod.toFixed(1)}).rgb * 2.0;
            rc += textureLod(reflMap, ruv + vec2(px.x, px.y * 0.6), ${lod.toFixed(1)}).rgb;
            rc += textureLod(reflMap, ruv + vec2(-px.x, px.y * 0.6), ${lod.toFixed(1)}).rgb;
            rc += textureLod(reflMap, ruv + vec2(0.0, px.y * 1.6), ${lod.toFixed(1)}).rgb;
            rc += textureLod(reflMap, ruv - vec2(0.0, px.y * 1.4), ${lod.toFixed(1)}).rgb;
            float fr = 0.05 + 0.95 * pow(1.0 - clamp(dot(normalize(vViewPosition), normal), 0.0, 1.0), 4.0);
            outgoingLight += min(rc / 6.0, vec3(4.0)) * fr * ${gain.toFixed(2)} * (1.25 - roughnessFactor * 0.6);
          }
          #include <opaque_fragment>`)
    }
    mat.customProgramCacheKey = () => `refl-${gain}-${lod}`
  }

  setSize(w: number, h: number) { this.target.setSize(Math.max(1, w >> 1), Math.max(1, h >> 1)) }

  render(scene: THREE.Scene, camera: THREE.PerspectiveCamera) {
    if (!this.enabled) return
    const c = this.cam, e = camera.matrixWorld.elements
    // 相机位置、视线与上方向关于 y=0 平面取镜像
    c.position.set(e[12], -e[13], e[14])
    c.up.set(e[4], -e[5], e[6])
    c.lookAt(e[12] - e[8], -(e[13] - e[9]), e[14] - e[10])
    c.near = camera.near
    c.far = camera.far
    c.updateMatrixWorld()
    c.projectionMatrix.copy(camera.projectionMatrix)
    c.projectionMatrixInverse.copy(camera.projectionMatrixInverse)
    this.uniforms.reflMatrix.value.set(0.5, 0, 0, 0.5, 0, 0.5, 0, 0.5, 0, 0, 0.5, 0.5, 0, 0, 0, 1)
      .multiply(c.projectionMatrix).multiply(c.matrixWorldInverse)
    // 反射目标不能在自身渲染时被采样
    this.uniforms.reflOn.value = 0
    this.uniforms.reflMap.value = null
    this.renderer.setRenderTarget(this.target)
    this.renderer.render(scene, c)
    this.renderer.setRenderTarget(null)
    this.uniforms.reflMap.value = this.target.texture
    this.uniforms.reflOn.value = 1
  }

  dispose() { this.target.dispose() }
}
