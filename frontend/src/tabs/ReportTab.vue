<script setup lang="ts">
import { computed, nextTick, onActivated, onDeactivated, ref, shallowRef, watch } from 'vue'
import { get } from '../api'
import ExportButton from '../components/ExportButton.vue'
import { INK, tooltip, useChart } from '../chart'
import { pct, productName } from '../store'

type Row = {
  t: number; total: number; ok: number; rework: number; scrap: number; yield_: number | null; takt: number | null
  run: number; wait: number; fault: number; idle: number; a: number | null; p: number | null; oee: number | null; energy: number; stored: number; shipped: number
}
type Report = {
  by: 'hour' | 'day'; now: number; since: number; rows: Row[]; total: Row
  products: { product: number; ok: number; rework: number; scrap: number }[]
  reasons: { code: string; device_name: string; text: string; count: number; seconds: number }[]
}
const RANGES = [['hour', 8, '近 8 小时'], ['hour', 24, '近 24 小时'], ['day', 7, '近 7 天'], ['day', 30, '近 30 天']] as const
const QTY = [['ok', '合格', INK.accent], ['rework', '返修', INK.warn], ['scrap', '报废', INK.fault]] as const
const TIME = [['run', '生产', INK.accent], ['wait', '无任务', '#6f8fd0'], ['fault', '故障', INK.fault], ['idle', '待机', '#66727a']] as const

const range = ref(1)
const table = ref(false)
const d = shallowRef<Report>()
const elQty = ref<HTMLElement>(), elTime = ref<HTMLElement>()
const qty = useChart(elQty, 'report'), time = useChart(elTime, 'report')
const query = computed(() => `by=${RANGES[range.value][0]}&count=${RANGES[range.value][1]}`)
let timer = 0

async function load() {
  const q = query.value
  try {
    const r = await get<Report>('/report?' + q)
    if (q === query.value) { d.value = r; await nextTick(); draw() }
  } catch { /* 断线时保留旧数据 */ }
}
const two = (n: number) => String(n).padStart(2, '0')
const label = (t: number, full = false) => {
  const x = new Date(t * 1000), day = `${x.getMonth() + 1}月${x.getDate()}日`
  if (d.value?.by === 'day') return day
  return `${full ? day + ' ' : ''}${two(x.getHours())}:00`
}
const dur = (v: number) => {
  const s = Math.round(v), m = Math.floor(s / 60)
  return m >= 60 ? `${Math.floor(m / 60)} 小时 ${m % 60} 分` : m ? `${m} 分 ${s % 60} 秒` : `${s} 秒`
}

function draw() {
  const r = d.value
  if (!r || table.value) return
  const unit = r.by === 'hour' ? 60 : 3600
  const base = (fmt: (x: Row) => string, max?: number) => ({
    animation: false, grid: { left: 40, right: 10, top: 10, bottom: 22 },
    tooltip: { ...tooltip, axisPointer: { type: 'shadow' as const, shadowStyle: { color: 'rgba(160,175,180,.1)' } }, formatter: (a: unknown) => { const x = r.rows[(a as { dataIndex: number }[])[0]?.dataIndex]; return x ? `${label(x.t, true)}<br>${fmt(x)}` : '' } },
    xAxis: { type: 'category', data: r.rows.map((x) => label(x.t)), axisLine: { lineStyle: { color: INK.axis } }, axisTick: { show: false }, axisLabel: { color: INK.faint, fontSize: 11, hideOverlap: true } },
    yAxis: { type: 'value', max, interval: max && max / (max === 24 ? 4 : 3), minInterval: 1, splitNumber: 3, axisLabel: { color: INK.faint, fontSize: 11 }, splitLine: { lineStyle: { color: INK.grid } } },
  })
  const bars = (defs: readonly (readonly [string, string, string])[], k: number) => defs.map(([key, name, color]) => ({
    name, type: 'bar', stack: 's', barMaxWidth: 26, barCategoryGap: '28%', itemStyle: { color, borderColor: '#202427', borderWidth: 1 },
    data: r.rows.map((x) => { const v = (x as unknown as Record<string, number>)[key] / k; return v > 0 ? v : null }),
  }))
  qty()?.setOption({ ...base((x) => `检测 <b>${x.total}</b> 件，合格率 <b>${pct(x.yield_)}</b> %<br>合格 ${x.ok}　返修 ${x.rework}　报废 ${x.scrap}<br>平均节拍 ${x.takt ?? '—'} s/件`), series: bars(QTY, 1) }, true)
  time()?.setOption({ ...base((x) => TIME.map(([k, n]) => `${n} <b>${dur(x[k])}</b>`).join('<br>') + `<br>综合效率 OEE ${pct(x.oee)} %`, r.by === 'hour' ? 60 : 24), series: bars(TIME, unit) }, true)
}
const sum = computed(() => {
  const t = d.value?.total
  return t ? [['检测产量', t.total, '件'], ['合格率', pct(t.yield_), '%'], ['平均节拍', t.takt ?? '—', 's/件'], ['综合效率 OEE', pct(t.oee), '%'], ['入库', t.stored, '件'], ['单件能耗', t.total ? ((t.energy * 1000) / t.total).toFixed(0) : '—', 'Wh']] : []
})
const worst = computed(() => Math.max(1, ...(d.value?.reasons.map((x) => x.seconds) ?? [])))
const listed = computed(() => [...(d.value?.rows ?? [])].reverse().filter((r) => r.total || r.run || r.wait || r.fault || r.idle))

watch(range, load)
watch(table, () => nextTick(() => { qty()?.resize(); time()?.resize(); draw() }))
onActivated(() => { load(); timer = window.setInterval(load, 5000) })
onDeactivated(() => clearInterval(timer))
</script>

<template>
  <div class="t">
    <div class="tb">
      <div class="seg"><button v-for="([, , n], i) in RANGES" :key="n" :class="{ on: range === i }" @click="range = i">{{ n }}</button></div>
      <dl><div v-for="[k, v, u] in sum" :key="k"><dt>{{ k }}</dt><dd class="n">{{ v }}<small>{{ u }}</small></dd></div></dl>
      <div class="seg end"><button :class="{ on: !table }" @click="table = false">图表</button><button :class="{ on: table }" @click="table = true">明细</button></div>
      <ExportButton :url="'/export/report.csv?' + query" />
    </div>
    <div v-show="!table" class="g">
      <section><header><b>产量<small>件</small></b><span v-for="[k, n, c] in QTY" :key="k"><i :style="{ background: c }" />{{ n }}</span></header><div ref="elQty" class="c" /></section>
      <section><header><b>时间构成<small>{{ d?.by === 'day' ? '小时' : '分钟' }}</small></b><span v-for="[k, n, c] in TIME" :key="k"><i :style="{ background: c }" />{{ n }}</span></header><div ref="elTime" class="c" /></section>
      <section class="why">
        <header><b>停机原因</b><span v-if="d">共 {{ dur(d.total.fault) }}</span></header>
        <ul v-if="d?.reasons.length">
          <li v-for="x in d.reasons" :key="x.code">
            <div><span>{{ x.text }}</span><em class="n">{{ x.count ? x.count + ' 次　' : '' }}{{ dur(x.seconds) }}</em></div>
            <div class="bar"><i :style="{ width: (x.seconds / worst) * 100 + '%' }" /></div>
          </li>
        </ul>
        <div v-else class="empty">该时段没有故障停机</div>
        <footer v-if="d?.products.length"><div v-for="p in d.products" :key="p.product"><span>{{ productName(p.product) }}</span><em class="n">{{ p.ok + p.rework + p.scrap }} 件，合格 {{ pct(p.ok / (p.ok + p.rework + p.scrap)) }} %</em></div></footer>
      </section>
    </div>
    <div v-show="table" class="sc">
      <table class="tbl"><thead><tr><th>时段</th><th class="r">产量</th><th class="r">合格</th><th class="r">返修</th><th class="r">报废</th><th class="r">合格率 %</th><th class="r">节拍 s</th><th class="r">生产</th><th class="r">无任务</th><th class="r">故障</th><th class="r">待机</th><th class="r">OEE %</th><th class="r">入库</th><th class="r">出库</th><th class="r">能耗 kWh</th></tr></thead>
        <tbody><tr v-for="r in listed" :key="r.t"><td class="n">{{ label(r.t, true) }}</td><td class="n r">{{ r.total }}</td><td class="n r">{{ r.ok }}</td><td class="n r">{{ r.rework }}</td><td class="n r">{{ r.scrap }}</td><td class="n r">{{ pct(r.yield_) }}</td><td class="n r">{{ r.takt ?? '—' }}</td><td class="n r">{{ dur(r.run) }}</td><td class="n r">{{ dur(r.wait) }}</td><td class="n r" :class="{ fault: r.fault > 0 }">{{ dur(r.fault) }}</td><td class="n r">{{ dur(r.idle) }}</td><td class="n r">{{ pct(r.oee) }}</td><td class="n r">{{ r.stored }}</td><td class="n r">{{ r.shipped }}</td><td class="n r">{{ r.energy.toFixed(2) }}</td></tr></tbody></table>
      <div v-if="!listed.length" class="empty">该时段没有生产记录</div>
    </div>
  </div>
</template>

<style scoped>
.t { height: 100%; display: flex; flex-direction: column; min-height: 0; }
.tb { display: flex; align-items: center; gap: 12px; padding: 6px 14px 5px; font-size: 12px; flex: none; }
.tb .seg, .tb .btn { flex: none; }
.tb .end { margin-left: auto; }
dl { display: flex; gap: 18px; margin: 0 0 0 6px; min-width: 0; overflow: hidden; }
dl div { display: flex; align-items: baseline; gap: 6px; white-space: nowrap; }
dt { color: var(--dim); }
dd { margin: 0; font-size: 15px; font-weight: 500; }
small { color: var(--faint); margin-left: 3px; font-size: 11px; font-weight: 400; }
.g { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) 290px; border-top: 1px solid var(--line); }
section { display: flex; flex-direction: column; min-height: 0; min-width: 0; padding: 6px 4px 2px; border-right: 1px solid var(--line); }
section:last-child { border: 0; }
header { display: flex; gap: 12px; padding: 0 10px; font-size: 12px; color: var(--dim); white-space: nowrap; overflow: hidden; flex: none; }
header b { color: var(--text); font-weight: 500; margin-right: auto; }
header i { display: inline-block; width: 9px; height: 9px; border-radius: 1px; margin-right: 5px; }
.c { flex: 1; min-height: 0; }
.why ul { list-style: none; margin: 4px 0 0; padding: 0 10px; flex: 1; min-height: 0; overflow-y: auto; font-size: 12px; }
.why li { padding: 3px 0 5px; }
.why li div:first-child, footer div { display: flex; justify-content: space-between; gap: 8px; }
.why li span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
em { font-style: normal; color: var(--dim); white-space: nowrap; }
.why .bar > i { background: var(--fault); }
.why .empty { flex: 1; padding: 20px 10px; }
footer span { white-space: nowrap; }
footer { flex: none; margin: 4px 10px 4px; padding-top: 5px; border-top: 1px solid var(--line); font-size: 12px; }
.sc { flex: 1; min-height: 0; overflow: auto; border-top: 1px solid var(--line); }
.tbl td, .tbl th { padding-left: 8px; padding-right: 8px; }
@media (max-width: 1700px) { dl div:nth-child(n + 5) { display: none; } }
@media (max-width: 1500px) { dl { gap: 12px; } dl div:nth-child(n + 3) { display: none; } .g { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) 230px; } header { gap: 8px; } }
@media (max-width: 1020px) { dl { display: none; } .g { grid-template-columns: 1fr; overflow: auto; } .g section { min-height: 220px; border-right: 0; } }
@media (max-width: 760px), (max-height: 500px) and (pointer: coarse) { .tb { flex-wrap: wrap; gap: 6px; padding: 6px 8px; } .tb .end { margin-left: 0; } .tb .btn { margin-left: auto; } }
</style>
