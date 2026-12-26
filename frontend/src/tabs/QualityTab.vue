<script setup lang="ts">
import { computed, onActivated, onDeactivated, onMounted, ref, shallowRef, watch } from 'vue'
import { get } from '../api'
import ExportButton from '../components/ExportButton.vue'
import TraceView from '../components/TraceView.vue'
import { INK, tooltip, useChart } from '../chart'
import { clock, dateTime, params, productName, status, ui } from '../store'

type P = { sn: number; order_no: string; product: number; result: 'OK' | 'RW' | 'SC'; dev: number; spindle_temp: number; tool_count: number; t_in: number; t_out: number }
const TEXT = { OK: '合格', RW: '返修', SC: '报废' }
const CLS = { OK: 'ok', RW: 'warn', SC: 'fault' }
const filter = ref('')
const find = ref<number | ''>('')
const search = () => { if (find.value !== '' && find.value > 0) ui.sn = Math.floor(find.value) }
const rows = shallowRef<P[]>([])
const recent = shallowRef<P[]>([])
const el = ref<HTMLElement>()
const chart = useChart(el)
let active = false
const tol = computed(() => [params.value.find((p) => p.key === 'tol_lower')?.value ?? -20, params.value.find((p) => p.key === 'tol_upper')?.value ?? 20])

async function load() {
  try {
    recent.value = (await get<P[]>('/parts?limit=80')).reverse()
    rows.value = filter.value ? await get<P[]>(`/parts?limit=200&result=${filter.value}`) : [...recent.value].reverse()
    draw()
  } catch { /* 断线 */ }
}
function draw() {
  const line = (y: number, t: string) => ({ yAxis: y, label: { formatter: t, color: INK.warn, position: 'insideStartTop' as const, fontSize: 11 } })
  const pts = (r: P['result']) => recent.value.filter((p) => p.result === r).map((p) => ({ value: [p.sn, p.dev], p }))
  chart()?.setOption({
    animation: false, grid: { left: 44, right: 14, top: 12, bottom: 24 },
    tooltip: { ...tooltip, trigger: 'item', formatter: (a: unknown) => { const p = (a as { data: { p?: P } }).data?.p; return p ? `序列号 ${p.sn}　${TEXT[p.result]}<br>偏差 <b>${p.dev.toFixed(1)}</b> µm<br>刀具第 ${p.tool_count} 件，主轴 ${p.spindle_temp} ℃<br>${clock(p.t_out)}` : '' } },
    xAxis: { type: 'value', scale: true, minInterval: 1, axisLine: { onZero: false, lineStyle: { color: INK.axis } }, axisTick: { show: false }, splitLine: { show: false }, axisLabel: { color: INK.faint, fontSize: 11, formatter: (v: number) => `#${v}` } },
    yAxis: { type: 'value', min: (v: { min: number }) => Math.min(tol.value[0] - 8, Math.floor(v.min - 4)), max: (v: { max: number }) => Math.max(tol.value[1] + 8, Math.ceil(v.max + 4)), axisLabel: { color: INK.faint, fontSize: 11 }, splitLine: { lineStyle: { color: INK.grid } }, splitNumber: 4 },
    series: [
      { type: 'line', data: recent.value.map((p) => [p.sn, p.dev]), showSymbol: false, silent: true, lineStyle: { width: 1, color: '#4a555b' }, tooltip: { show: false },
        markLine: { silent: true, symbol: 'none', lineStyle: { color: INK.warn, type: 'dashed', width: 1 }, data: [line(tol.value[1], '上偏差'), line(tol.value[0], '下偏差')] } },
      { type: 'scatter', data: pts('OK'), symbolSize: 8, itemStyle: { color: INK.accent } },
      { type: 'scatter', data: pts('RW'), symbol: 'triangle', symbolSize: 11, itemStyle: { color: INK.warn } },
      { type: 'scatter', data: pts('SC'), symbol: 'diamond', symbolSize: 12, itemStyle: { color: INK.fault } },
    ],
  })
}
onMounted(() => chart()?.on('click', (e) => { const p = (e.data as { p?: P })?.p; if (p) ui.sn = p.sn }))
watch(() => status.value?.kpi.total, () => active && setTimeout(load, 300))
watch(tol, draw)
watch(filter, load)
onMounted(load)
onActivated(() => { active = true; load() })
onDeactivated(() => { active = false })
</script>

<template>
  <div class="wrap" :class="{ one: ui.sn != null }">
    <div class="l" :class="{ off: ui.sn != null }">
      <div class="h"><b>尺寸偏差（µm，最近 80 件）</b><span class="ok2">● 合格</span><span class="warn">▲ 返修</span><span class="fault">◆ 报废</span></div>
      <div ref="el" class="c" />
    </div>
    <TraceView v-if="ui.sn != null" :sn="ui.sn" @close="ui.sn = null" />
    <div v-else class="rr">
      <div class="tb"><div class="seg"><button v-for="[k, n] in [['', '全部'], ['OK', '合格'], ['RW', '返修'], ['SC', '报废']]" :key="k" :class="{ on: filter === k }" @click="filter = k">{{ n }}</button></div><form class="find" @submit.prevent="search"><input v-model.number="find" type="number" min="1" placeholder="序列号" aria-label="按序列号查询" /><button class="btn sm">查询</button></form><ExportButton url="/export/parts.csv" /></div>
      <div class="sc"><table class="tbl"><thead><tr><th>序列号</th><th>任务号</th><th>产品</th><th>判定</th><th class="r">偏差 µm</th><th class="r">刀具计数</th><th class="r">主轴 ℃</th><th>检测时间</th></tr></thead>
        <tbody><tr v-for="p in rows" :key="p.sn" class="go" title="查看全过程" @click="ui.sn = p.sn"><td class="n sn">{{ p.sn }}</td><td class="n">{{ p.order_no }}</td><td>{{ productName(p.product) }}</td><td :class="CLS[p.result]">{{ TEXT[p.result] }}</td><td class="n r">{{ p.dev > 0 ? '+' : '' }}{{ p.dev.toFixed(1) }}</td><td class="n r">{{ p.tool_count }}</td><td class="n r">{{ p.spindle_temp?.toFixed(1) }}</td><td class="n">{{ dateTime(p.t_out) }}</td></tr></tbody></table>
        <div v-if="!rows.length" class="empty">没有检测记录</div></div>
    </div>
  </div>
</template>

<style scoped>
.wrap { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); height: 100%; }
.wrap.one { grid-template-columns: minmax(0, .75fr) minmax(0, 1.25fr); }
.l { display: flex; flex-direction: column; border-right: 1px solid var(--line); min-height: 0; padding: 8px 4px 2px; }
.h { display: flex; gap: 14px; padding: 0 10px; font-size: 12px; white-space: nowrap; }
.h b { font-weight: 500; margin-right: auto; overflow: hidden; text-overflow: ellipsis; }
.ok2 { color: var(--accent); }
.c { flex: 1; min-height: 0; }
.rr { display: flex; flex-direction: column; min-height: 0; min-width: 0; }
.tb { display: flex; align-items: center; gap: 8px; padding: 6px 10px; }
.find { margin-left: auto; display: flex; gap: 5px; }
.find input { width: 74px; height: 23px; font-size: 12px; }
.go { cursor: pointer; }
.sn { color: var(--accent); }
.sc { overflow: auto; flex: 1; }
.tbl td, .tbl th { padding-left: 8px; padding-right: 8px; }
@media (max-width: 1020px) { .wrap, .wrap.one { grid-template-columns: minmax(0, 1fr); grid-auto-rows: max-content; overflow: auto; } .l { height: 260px; } }
@media (max-width: 760px), (max-height: 500px) and (pointer: coarse) { .tb { flex-wrap: wrap; } .find { margin-left: 0; } .l.off { display: none; } }
</style>
