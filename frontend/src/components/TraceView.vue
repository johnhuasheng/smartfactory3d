<script setup lang="ts">
import { ref, shallowRef, watch } from 'vue'
import { get } from '../api'
import { clock, dateTime, deviceName, productName, selected, status } from '../store'
import type { Trace } from '../types'

const props = defineProps<{ sn: number }>()
const emit = defineEmits<{ close: [] }>()
const d = shallowRef<Trace | null>(null)
const err = ref('')
const TEXT = { OK: '合格', RW: '返修', SC: '报废' }, CLS = { OK: 'ok', RW: 'warn', SC: 'fault' }

async function load() {
  const sn = props.sn
  try {
    const r = await get<Trace>('/parts/' + sn)
    if (sn === props.sn) { d.value = r; err.value = '' }
  } catch (e) { if (sn === props.sn) { d.value = null; err.value = (e as Error).message } }
}
watch(() => props.sn, load, { immediate: true })
// 工件尚未入库时随产线进度刷新；入库后还可能出库
watch(() => [status.value?.kpi.total, status.value?.kpi.stored, status.value?.kpi.shipped, status.value?.stations[3].step], () => setTimeout(load, 250))
const gap = (i: number) => (i ? d.value!.steps[i].t - d.value!.steps[i - 1].t : 0)
</script>

<template>
  <div class="tv">
    <div class="tb"><button class="btn sm" @click="emit('close')">返回列表</button><b>序列号 {{ sn }}</b>
      <template v-if="d"><span :class="CLS[d.result]">{{ TEXT[d.result] }}</span><span class="dim">{{ productName(d.product) }}</span><span class="dim n">任务 {{ d.order_no }}</span><span class="end">当前位置：{{ d.place }}</span></template></div>
    <div v-if="err" class="empty">{{ err }}</div>
    <div v-else-if="d" class="sc">
      <ol><li v-for="(s, i) in d.steps" :key="i"><span class="n t">{{ clock(s.t) }}</span><span class="n g">{{ i ? '+' + gap(i).toFixed(1) + ' s' : '' }}</span><i />
        <button @click="selected = s.device">{{ deviceName(s.device) }}</button><div><b>{{ s.text }}</b><span v-for="x in s.info" :key="x">{{ x }}</span></div></li></ol>
      <p class="sum">{{ d.finished ? '全过程用时' : '已在线' }} <b class="n">{{ d.seconds.toFixed(1) }}</b> 秒，<template v-if="d.alarms.length">期间发生 {{ d.alarms.length }} 次报警：</template><template v-else>期间没有报警。</template></p>
      <div v-for="a in d.alarms" :key="a.code + a.raised" class="al"><b :class="a.level">{{ a.code }}</b>{{ a.text }}<span class="n faint">{{ dateTime(a.raised) }}{{ a.cleared ? ' 至 ' + clock(a.cleared) : '，未清除' }}</span></div>
    </div>
  </div>
</template>

<style scoped>
.tv { display: flex; flex-direction: column; min-height: 0; min-width: 0; height: 100%; }
.tb { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 12px; padding: 6px 10px; border-bottom: 1px solid var(--line); }
.tb b { font-weight: 600; }
.end { margin-left: auto; color: var(--accent); }
.sc { overflow: auto; flex: 1; padding: 6px 14px 8px; }
ol { list-style: none; margin: 0; padding: 0; }
li { display: grid; grid-template-columns: 58px 58px 9px 92px 1fr; gap: 8px; align-items: baseline; position: relative; padding: 3px 0; line-height: 1.45; }
li i { width: 9px; height: 9px; border-radius: 50%; border: 2px solid var(--accent); background: var(--panel); align-self: start; margin-top: 5px; z-index: 1; }
li:not(:last-child)::before { content: ''; position: absolute; left: 136px; top: 12px; height: 100%; width: 1px; background: #4a5359; }
.t { color: var(--dim); }
.g { color: var(--faint); font-size: 12px; text-align: right; }
li button { border: 0; background: none; padding: 0; cursor: pointer; text-align: left; color: var(--dim); }
li button:hover { color: var(--accent); }
li b { font-weight: 500; margin-right: 12px; }
li div span { color: var(--dim); font-size: 12px; margin-right: 12px; }
.sum { margin: 8px 0 4px; padding-top: 6px; border-top: 1px solid var(--line); color: var(--dim); font-size: 12px; }
.sum b { color: var(--text); }
.al { font-size: 12px; display: flex; gap: 10px; }
.al b { font-weight: 500; }
@media (max-width: 760px) { .tb .end { margin-left: 0; } li { grid-template-columns: 56px 9px 1fr; } li:not(:last-child)::before { left: 68px; } .g { display: none; } li button { grid-column: 3; } li div { grid-column: 3; } }
</style>
