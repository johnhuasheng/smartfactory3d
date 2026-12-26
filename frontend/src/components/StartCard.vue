<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { send } from '../api'
import { orders, status } from '../store'

/** 打开系统后产线处于停机状态时，提供一步到位的启动方式；关闭或用操作面板动过产线后，本次不再出现 */
const closed = ref(false)
const busy = ref(false)
const s = computed(() => status.value)
const noOrder = computed(() => !orders.value.some((o) => o.status === 'active' || o.status === 'waiting'))
const show = computed(() => !closed.value && !!s.value && (busy.value || (['stopped', 'idle'].includes(s.value.state) && s.value.mode === 'auto' && !s.value.track_lost && !s.value.alarms.some((a) => a.level === 'fault'))))

watch(() => s.value?.state, (x) => { if (!busy.value && (x === 'run' || x === 'resetting')) closed.value = true })

const settled = () => new Promise<boolean>((ok) => {
  const t = setInterval(() => {
    const x = s.value!
    if (x.state === 'resetting') return
    clearInterval(t)
    ok(x.homed && x.state === 'idle')
  }, 200)
})
async function begin() {
  busy.value = true
  try {
    if (noOrder.value && !(await send('/orders', { product: 1, qty: 20, priority: 5, note: '' }, { quiet: true }))) return
    if (!s.value!.homed || s.value!.state === 'stopped') {
      if (!(await send('/control/reset', undefined, { quiet: true }))) return
      await new Promise((r) => setTimeout(r, 400))       // 等状态推送反映复位过程
      if (!(await settled())) return
    }
    closed.value = await send('/control/start', undefined, { quiet: true })
  } finally { busy.value = false }
}
</script>

<template>
  <div v-if="show" class="card" role="dialog" aria-label="开始生产">
    <p v-if="busy">设备正在回原点，完成后自动启动…</p>
    <p v-else-if="noOrder">产线已停机，也没有待生产的任务。开始后会新建一个 20 件的任务，并自动复位、启动。</p>
    <p v-else>产线已停机。开始后设备先回原点，再自动启动生产。</p>
    <div class="keys"><button class="btn primary" :disabled="busy" @click="begin">开始生产</button><button class="btn" :disabled="busy" @click="closed = true">自己操作</button></div>
  </div>
</template>

<style scoped>
.card { position: absolute; z-index: 6; left: 50%; bottom: 16px; transform: translateX(-50%); width: min(400px, calc(100% - 24px)); padding: 12px 14px; background: rgba(32, 36, 39, .96); border: 1px solid #4a545a; border-radius: 4px; }
p { margin: 0 0 10px; }
.keys { display: flex; gap: 8px; }
.primary { flex: 1; }
@media (max-width: 760px), (max-height: 500px) and (pointer: coarse) { .card { bottom: 6px; width: calc(100% - 12px); padding: 9px 12px; } p { margin-bottom: 7px; } }
</style>
