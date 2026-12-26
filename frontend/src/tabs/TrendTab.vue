<script setup lang="ts">
import { computed, onActivated, onDeactivated, ref, shallowRef, watch } from 'vue'
import { get } from '../api'
import ExportButton from '../components/ExportButton.vue'
import TrendChart from '../components/TrendChart.vue'
import { params } from '../store'

type H = { ts: number; total: number; ok: number; yield: number | null; takt: number | null; uph: number | null; temp: number; load: number; power: number; pressure: number }
const RANGES: [number, string][] = [[10, '10 分钟'], [60, '1 小时'], [480, '8 小时'], [1440, '24 小时']]
const range = ref(10)
const rows = shallowRef<H[]>([])
let timer = 0
const load = async () => { try { rows.value = await get<H[]>(`/history?minutes=${range.value}`) } catch { /* 断线时保留旧数据 */ } }
watch(range, load)
onActivated(() => { load(); timer = window.setInterval(load, 4000) })
onDeactivated(() => clearInterval(timer))
const col = (f: (r: H) => number | null) => computed(() => rows.value.map((r) => [r.ts * 1000, f(r)] as [number, number | null]))
const total = col((r) => r.total), yld = col((r) => (r.yield == null ? null : r.yield * 100)), takt = col((r) => r.takt)
const temp = col((r) => r.temp), load_ = col((r) => r.load), power = col((r) => r.power)
const warnT = computed(() => params.value.find((p) => p.key === 'temp_warn')?.value ?? 62)
const yMin = computed(() => Math.max(0, Math.min(90, Math.floor(Math.min(...yld.value.map((r) => r[1] ?? 100)) / 10) * 10)))
// 温度接近预警线时才显示参考线，避免压缩正常波动
const limit = computed<[number, string] | undefined>(() => (rows.value.some((r) => r.temp > warnT.value - 12) ? [warnT.value, '预警'] : undefined))
</script>

<template>
  <div class="t">
    <div class="tb">
      <div class="seg"><button v-for="[m, n] in RANGES" :key="m" :class="{ on: range === m }" @click="range = m">{{ n }}</button></div>
      <span class="faint">时间轴为仿真时钟，每 2 秒采样一次</span>
      <ExportButton url="/export/history.csv" />
    </div>
    <div v-if="rows.length > 1" class="g">
      <TrendChart title="检测产量" unit="件" :data="total" :digits="0" :min="0" /><TrendChart title="累计合格率" unit="%" :data="yld" :min="yMin" :max="100" /><TrendChart title="平均节拍" unit="s/件" :data="takt" />
      <TrendChart title="主轴温度" unit="℃" :data="temp" :limit="limit" /><TrendChart title="主轴负载" unit="%" :data="load_" :min="0" /><TrendChart title="总功率" unit="kW" :data="power" :digits="2" :min="0" />
    </div>
    <div v-else class="empty">正在积累历史数据…</div>
  </div>
</template>

<style scoped>
.t { height: 100%; display: flex; flex-direction: column; padding: 6px 10px 4px; }
.tb { display: flex; align-items: center; gap: 12px; padding: 0 4px 5px; font-size: 12px; }
.tb .btn { margin-left: auto; }
.g { flex: 1; min-height: 0; display: grid; grid-template: 1fr 1fr / 1fr 1fr 1fr; gap: 4px 10px; }
@media (max-width: 760px), (max-height: 500px) { .g { grid-template: none / 1fr; grid-auto-rows: 170px; overflow-y: auto; } .tb .faint { display: none; } }
</style>
