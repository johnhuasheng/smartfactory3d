<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { INK, tooltip, useChart } from '../chart'
import { clock, dateTime } from '../store'

const p = defineProps<{ title: string; unit: string; data: [number, number | null][]; digits?: number; min?: number; max?: number; limit?: [number, string]; area?: boolean }>()
const el = ref<HTMLElement>()
const chart = useChart(el, 'trend')
const last = () => { for (let i = p.data.length - 1; i >= 0; i--) if (p.data[i][1] != null) return p.data[i][1]!.toFixed(p.digits ?? 1); return '—' }

function draw() {
  const span = p.data.length ? p.data[p.data.length - 1][0] - p.data[0][0] : 0
  chart()?.setOption({
    animation: false,
    grid: { left: 42, right: 12, top: 8, bottom: 20 },
    tooltip: { ...tooltip, formatter: (a: unknown) => { const d = (a as { data: [number, number | null] }[])[0]?.data; return d ? `${dateTime(d[0] / 1000)}<br>${p.title} <b>${d[1] == null ? '—' : d[1].toFixed(p.digits ?? 1)}</b> ${p.unit}` : '' } },
    xAxis: { type: 'time', splitNumber: 4, axisLine: { lineStyle: { color: INK.axis } }, axisTick: { show: false }, axisLabel: { color: INK.faint, fontSize: 11, hideOverlap: true, formatter: (v: number) => (span > 7.2e6 ? clock(v / 1000).slice(0, 5) : clock(v / 1000)) } },
    yAxis: { type: 'value', scale: true, min: p.min, max: p.max, splitNumber: 3, axisLabel: { color: INK.faint, fontSize: 11 }, splitLine: { lineStyle: { color: INK.grid } } },
    series: [{
      type: 'line', data: p.data, showSymbol: false, symbolSize: 8, lineStyle: { width: 2, color: INK.accent }, itemStyle: { color: INK.accent }, connectNulls: false,
      markLine: p.limit ? { silent: true, symbol: 'none', lineStyle: { color: INK.warn, type: 'dashed', width: 1 }, label: { formatter: p.limit[1], color: INK.warn, fontSize: 11, position: 'insideEndTop' }, data: [{ yAxis: p.limit[0] }] } : undefined,
    }],
  })
}
onMounted(draw)
watch(() => p.data, draw)
</script>

<template>
  <div class="tc"><div class="h"><span>{{ title }}</span><b class="n">{{ last() }}<small>{{ unit }}</small></b></div><div ref="el" class="c" /></div>
</template>

<style scoped>
.tc { display: flex; flex-direction: column; min-height: 0; min-width: 0; }
.h { display: flex; justify-content: space-between; font-size: 12px; color: var(--dim); padding: 0 12px 0 6px; line-height: 1.4; }
.h b { color: var(--text); font-weight: 500; font-size: 13px; }
.h small { color: var(--faint); margin-left: 3px; }
.c { flex: 1; min-height: 0; }
</style>
