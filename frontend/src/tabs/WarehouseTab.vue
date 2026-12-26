<script setup lang="ts">
import { computed, ref } from 'vue'
import { send } from '../api'
import { config, dateTime, openTrace, productName, warehouse } from '../store'

const L = computed(() => config.value!.layout)
const map = computed(() => new Map(warehouse.value.rack.map((r) => [`${r.col}-${r.level}`, r])))
const at = (c: number, l: number) => map.value.get(`${c}-${l}`)
const queued = (c: number, l: number) => warehouse.value.requests.some((r) => r[0] === c && r[1] === l)
const pick = ref<[number, number] | null>(null)
const cur = computed(() => (pick.value ? at(...pick.value) : undefined))
const stock = computed(() => config.value!.products.map((p) => { const x = warehouse.value.rack.filter((r) => r.product === p.id); return { ...p, totes: x.length, qty: x.reduce((a, r) => a + r.qty, 0) } }))
</script>

<template>
  <div class="wrap">
    <div class="map" :style="{ gridTemplateColumns: `34px repeat(${L.RACK_COLS}, 1fr)` }">
      <template v-for="l in L.RACK_LEVELS" :key="l">
        <span class="ax n">{{ L.RACK_LEVELS - l + 1 }} 层</span>
        <button v-for="c in L.RACK_COLS" :key="c" class="cell" :class="{ full: at(c, L.RACK_LEVELS - l + 1), q: queued(c, L.RACK_LEVELS - l + 1), sel: pick && pick[0] === c && pick[1] === L.RACK_LEVELS - l + 1 }" @click="pick = [c, L.RACK_LEVELS - l + 1]">
          <template v-if="at(c, L.RACK_LEVELS - l + 1)"><b>{{ productName(at(c, L.RACK_LEVELS - l + 1)!.product).split(' ')[0] }}</b><span class="n">{{ at(c, L.RACK_LEVELS - l + 1)!.qty }} 件{{ queued(c, L.RACK_LEVELS - l + 1) ? '，待出库' : '' }}</span></template>
        </button>
      </template>
      <span /><span v-for="c in L.RACK_COLS" :key="c" class="ax n c">{{ c }} 列</span>
    </div>
    <div class="info">
      <template v-if="pick">
        <div class="sec-h"><span>{{ pick[0] }} 列 {{ pick[1] }} 层</span></div>
        <dl v-if="cur"><dt>产品</dt><dd>{{ productName(cur.product) }}</dd><dt>数量</dt><dd class="n">{{ cur.qty }} 件</dd><dt>生产任务</dt><dd class="n">{{ cur.order }}</dd><dt>入库时间</dt><dd class="n">{{ dateTime(cur.time) }}</dd><dt>序列号</dt><dd class="n"><button v-for="s in cur.sns" :key="s" class="sn" title="查看全过程" @click="openTrace(s)">{{ s }}</button></dd></dl>
        <p v-else class="dim">该货位为空</p>
        <button v-if="cur" class="btn primary" :disabled="queued(...pick)" @click="send('/warehouse/ship', { col: pick[0], level: pick[1] })">{{ queued(...pick) ? '已在出库队列' : '出库' }}</button>
      </template>
      <p v-else class="dim">选择货位查看库存并出库</p>
      <div class="sec-h sum"><span>库存汇总</span><span class="n">{{ warehouse.rack.length }} / {{ L.RACK_COLS * L.RACK_LEVELS }} 货位</span></div>
      <dl><template v-for="p in stock" :key="p.id"><dt>{{ p.name }}</dt><dd class="n">{{ p.totes }} 箱 {{ p.qty }} 件</dd></template></dl>
    </div>
  </div>
</template>

<style scoped>
.wrap { display: grid; grid-template-columns: 1fr 290px; height: 100%; }
.map { display: grid; gap: 4px; padding: 10px 12px 6px; grid-auto-rows: minmax(0, 1fr); min-height: 0; }
.map > .c { text-align: center; }
.ax { color: var(--faint); font-size: 12px; align-self: center; }
.cell { border: 1px solid #343b40; background: #1a1d20; border-radius: 2px; cursor: pointer; display: flex; align-items: center; justify-content: space-between; padding: 0 8px; min-width: 0; font-size: 12px; overflow: hidden; white-space: nowrap; }
.cell:hover { border-color: #5d686f; }
.cell.full { background: #24423f; border-color: #35635e; }
.cell.q { border-color: var(--warn); }
.cell.sel { outline: 2px solid var(--accent); outline-offset: -1px; }
.cell b { font-weight: 500; }
.cell span { color: #b4c8c5; }
.info { border-left: 1px solid var(--line); padding: 10px 14px; overflow: auto; }
.info p { margin: 0 0 8px; }
.info .btn { width: 100%; margin-top: 8px; }
.info .sn { border: 0; background: none; color: var(--accent); cursor: pointer; padding: 0 0 0 8px; text-decoration: underline; }
.sum { margin-top: 14px; }
dl { display: grid; grid-template-columns: auto 1fr; margin: 0; font-size: 12px; line-height: 1.8; }
dt { color: var(--dim); }
dd { margin: 0; text-align: right; }
@media (max-width: 1020px) { .wrap { grid-template-columns: minmax(0, 1fr); grid-auto-rows: max-content; overflow: auto; } .map { overflow-x: auto; min-height: 220px; } .info { border-left: 0; } }
@media (max-width: 760px) { .cell { padding: 0 3px; justify-content: center; font-size: 11px; } .cell b { display: none; } }
</style>
