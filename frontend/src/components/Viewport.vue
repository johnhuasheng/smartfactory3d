<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { toast } from '../api'
import { bit, config, firstFrame, mobile, onFrame, prefs, selected, status } from '../store'
import StartCard from './StartCard.vue'
import { FactoryScene, type FollowTarget, type Quality, type ViewMode } from '../three/FactoryScene'

const host = ref<HTMLElement>()
const view = ref<ViewMode>('free')
const target = ref<FollowTarget>('robot')
const labels = ref(!mobile.value)
const quality = ref<Quality>((prefs.get('sf-quality') as Quality) || (mobile.value ? 'medium' : 'high'))
const fps = ref(0)
const failed = ref('')
let scene: FactoryScene | null = null
let off = () => {}
let slow = 0

const setView = (m: ViewMode) => { view.value = m; scene?.setView(m) }
watch(target, (t) => scene?.setFollow(t))
watch(labels, (v) => scene?.setLabels(v))
watch(quality, (q) => { prefs.set('sf-quality', q); scene?.setQuality(q); slow = 0 })
watch(selected, (id) => scene?.select(id))
watch(status, (s) => s && scene?.setStatus(s, bit))

function focus() {
  if (!selected.value) return toast('请先选择一台设备', false)
  view.value = 'free'
  scene?.focusDevice(selected.value)
}

onMounted(() => {
  try {
    scene = new FactoryScene(host.value!, config.value!, mobile.value)
  } catch (e) {
    failed.value = '浏览器无法启用 WebGL，请更新显卡驱动或开启硬件加速。'
    console.error(e)
    return
  }
  scene.setQuality(quality.value)
  scene.setLabels(labels.value)
  scene.onPick = (id) => (selected.value = id)
  scene.onFps = (v) => {
    fps.value = Math.round(v)
    // 帧率持续过低时自动降低画质，用户可再手动调高
    slow = v < (mobile.value ? 17 : 22) && !document.hidden ? slow + 1 : 0
    if (slow >= 5 && quality.value !== 'low' && !prefs.get('sf-quality-lock')) {
      quality.value = quality.value === 'high' ? 'medium' : 'low'
      toast('帧率较低，已自动降低画质')
    }
  }
  off = onFrame((f) => scene!.pushFrame(f))
  if (firstFrame.value) scene.pushFrame(firstFrame.value)
  if (status.value) scene.setStatus(status.value, bit)
  ;(window as unknown as { __scene: FactoryScene }).__scene = scene
})
onBeforeUnmount(() => { off(); scene?.dispose() })
const pickQuality = (e: Event) => { prefs.set('sf-quality-lock', '1'); quality.value = (e.target as HTMLSelectElement).value as Quality }
</script>

<template>
  <div class="vp" :class="{ phone: mobile }">
    <div ref="host" class="host" />
    <div v-if="failed" class="fail">{{ failed }}</div>
    <div class="tools">
      <div class="seg">
        <button :class="{ on: view === 'free' }" @click="setView('free')">自由视角</button>
        <button :class="{ on: view === 'top' }" @click="setView('top')">俯视</button>
        <button :class="{ on: view === 'follow' }" @click="setView('follow')">设备跟随</button>
      </div>
      <select v-if="view === 'follow'" v-model="target" aria-label="跟随目标">
        <option value="robot">机器人夹爪</option><option value="part">工件</option><option value="crane">堆垛机</option><option value="cnc">加工中心</option>
      </select>
      <button class="btn" :disabled="!selected" @click="focus">{{ mobile ? '聚焦' : '聚焦所选设备' }}</button>
    </div>
    <div class="tools end">
      <span class="n fps">{{ fps }} fps</span>
      <select :value="quality" aria-label="画质" @change="pickQuality"><option value="high">高画质</option><option value="medium">中画质</option><option value="low">低画质</option></select>
      <button class="btn" :class="{ on: labels }" :aria-pressed="labels" @click="labels = !labels">设备标签</button>
    </div>
    <StartCard />
    <slot />
  </div>
</template>

<style scoped>
.vp { position: relative; flex: 1; min-height: 0; overflow: hidden; background: #1a1d20; }
.host { position: absolute; inset: 0; }
.host :deep(canvas) { display: block; }
.tools { position: absolute; top: 10px; left: 12px; display: flex; gap: 8px; align-items: center; z-index: 5; }
.tools.end { left: auto; right: 12px; }
.tools select { height: 28px; background: var(--raised); }
.fps { height: 28px; line-height: 28px; padding: 0 10px; background: rgba(32, 36, 39, .88); border-radius: 3px; color: var(--dim); }
.tools .btn:disabled { opacity: 1; color: #77828a; }
.fail { position: absolute; inset: 0; display: grid; place-items: center; color: var(--warn); }
@media (max-width: 760px) { .tools.end { top: 46px; left: 12px; right: auto; } }
.vp.phone { flex: none; }
.phone .tools { top: 6px; left: 6px; gap: 5px; }
.phone .tools.end { top: auto; bottom: 6px; left: 6px; }
.phone .tools .btn, .phone .tools select { font-size: 12px; padding: 0 8px; }
</style>
