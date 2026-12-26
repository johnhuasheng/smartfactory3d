<script setup lang="ts">
import { computed, ref } from 'vue'
import { send } from '../api'
import { orders, status } from '../store'

defineProps<{ compact?: boolean }>()
const s = computed(() => status.value!)
const st = computed(() => s.value.state)
const confirmClear = ref(false)
let timer = 0
function clear() {
  if (!confirmClear.value) {
    confirmClear.value = true
    timer = window.setTimeout(() => (confirmClear.value = false), 4000)
    return
  }
  clearTimeout(timer)
  confirmClear.value = false
  send('/control/clear')
}
/** 根据当前状态给出下一步操作提示 */
const hint = computed(() => {
  const x = s.value
  const f = x.alarms.find((a) => a.level === 'fault')
  if (x.estop) return '急停已锁定。确认现场安全后释放急停，再复位。'
  if (f) return `${f.text}：${f.hint}。`
  if (x.mode === 'manual') return '手动模式：在下方设备详情中操作单台设备。'
  if (x.track_lost) return '手动操作移动过物料，请先清线，再复位、启动。'
  if (x.state === 'run' && !x.order && !orders.value.some((o) => o.status === 'waiting')) return '生产任务已全部完成。在“生产任务”中新建任务后继续生产。'
  if (x.state === 'run') return '自动运行中。停止时各工站会完成当前动作。'
  if (x.state === 'stopping') return '正在完成当前动作，随后停机。'
  if (x.state === 'resetting') return '设备正在返回原点。'
  if (!x.homed) return '设备未回原点，请先按“复位”。'
  return '设备已就绪，可以启动。'
})
</script>

<template>
  <section class="sec" :class="{ compact }">
    <div class="sec-h"><span>操作面板</span><p v-if="compact" class="hint" :class="{ bad: st === 'fault' || st === 'estop' }">{{ hint }}</p>
      <div class="seg">
        <button :class="{ on: s.mode === 'auto' }" @click="send('/control/auto')">自动</button>
        <button :class="{ on: s.mode === 'manual' }" @click="send('/control/manual')">手动</button>
      </div>
    </div>
    <div class="grid">
      <button class="key start" :class="{ lit: st === 'run', go: s.homed && !s.track_lost && (st === 'idle' || st === 'stopped') }" :disabled="s.mode !== 'auto' || st === 'run'" @click="send('/control/start')">启动</button>
      <button class="key" :class="{ lit: st === 'stopping' }" :disabled="st !== 'run'" @click="send('/control/stop')">停止</button>
      <button class="key" :class="{ next: (st === 'stopped' && !s.homed) || st === 'fault', lit: st === 'resetting' }" :disabled="['run', 'stopping', 'resetting'].includes(st)" @click="send('/control/reset')">复位</button>
      <button class="key" :class="{ ask: confirmClear }" :disabled="['run', 'stopping', 'resetting', 'estop'].includes(st)" @click="clear">{{ confirmClear ? '确认清线' : '清线' }}</button>
      <button class="estop" :class="{ locked: s.estop }" :aria-pressed="s.estop" @click="send(s.estop ? '/control/estop_release' : '/control/estop')">
        <span>{{ s.estop ? '释放' : '急停' }}</span>
      </button>
    </div>
    <p v-if="!compact" class="hint" :class="{ bad: st === 'fault' || st === 'estop' }">{{ hint }}</p>
  </section>
</template>

<style scoped>
.grid { display: grid; grid-template-columns: 1fr 1fr 92px; gap: 8px; }
.key { height: 42px; border: 1px solid #4a545a; border-radius: 3px; background: var(--raised); cursor: pointer; font-size: 14px; font-weight: 600; }
.key:hover:not(:disabled) { background: var(--hover); }
.key:disabled { color: #67727a; border-color: #383f45; cursor: not-allowed; }
.key.go:not(:disabled) { background: #20756c; border-color: #2b8f85; color: #fff; }
.key.go:hover:not(:disabled) { background: #268378; }
.key.lit { border-color: var(--ok); color: var(--ok); background: #1f3329; }
.key.next { border-color: var(--accent); color: #a6e3db; }
.key.ask { background: #5a4419; border-color: var(--warn); color: #f6dca4; }
.key:focus-visible, .estop:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.estop { grid-area: 1 / 3 / 3 / 4; border-radius: 6px; border: 1px solid #8f7a27; background: #c9a526; cursor: pointer; padding: 6px; display: grid; place-items: center; }
.estop span { width: 74px; height: 74px; border-radius: 50%; background: #bf3426; border: 3px solid #8e2419; display: grid; place-items: center; font-size: 16px; font-weight: 700; color: #fff; }
.estop:hover span { background: #cf3d2d; }
.estop.locked span { background: #7e2018; border-color: #5d150e; }
.hint { margin: 10px 0 0; padding: 6px 10px; background: #1a1d20; border-left: 2px solid var(--accent); font-size: 12px; color: #b9c3c7; min-height: 48px; }
.hint.bad { border-left-color: var(--fault); color: #eebfb7; }
.compact { padding: 7px 10px; }
.compact .sec-h { position: relative; margin-bottom: 7px; gap: 10px; }
.compact .sec-h > span { display: none; }
.compact .sec-h .seg { flex: none; order: 2; }
.compact .grid { grid-template-columns: repeat(4, 1fr) 62px; gap: 6px; }
.compact .key { height: 44px; padding: 0; }
.compact .estop { grid-area: 1 / 5; padding: 2px; }
.compact .estop span { width: 38px; height: 38px; border-width: 2px; font-size: 12px; }
.compact .hint { flex: 1; margin: 0; padding: 4px 8px; min-height: 0; line-height: 1.4; }
</style>
