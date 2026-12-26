<script setup lang="ts">
import { computed } from 'vue'
import { send } from '../api'
import { duration, num, pct, status } from '../store'

const k = computed(() => status.value!.kpi)
const oee = computed(() => [['时间开动率', k.value.oee.a], ['性能开动率', k.value.oee.p], ['合格品率', k.value.oee.q]] as [string, number | null][])
</script>

<template>
  <section class="sec">
    <div class="sec-h"><span>生产指标</span><button class="btn sm" @click="send('/stats/reset')">统计清零</button></div>
    <div class="big">
      <div><label>检测产量</label><b class="n">{{ k.total }}</b><small>件</small></div>
      <div><label>合格率</label><b class="n">{{ pct(k.yield_) }}</b><small>%</small></div>
      <div><label>平均节拍</label><b class="n">{{ num(k.takt) }}</b><small>s/件</small></div>
      <div><label>小时产能</label><b class="n">{{ num(k.uph, 0) }}</b><small>件/h</small></div>
    </div>
    <div class="split n" v-if="k.total">
      <i class="a" :style="{ flex: k.ok }" /><i class="b" :style="{ flex: k.rework }" /><i class="c" :style="{ flex: k.scrap }" />
    </div>
    <div class="legend">
      <span><i class="a" />合格 <b class="n">{{ k.ok }}</b></span><span><i class="b" />返修 <b class="n">{{ k.rework }}</b></span>
      <span><i class="c" />报废 <b class="n">{{ k.scrap }}</b></span><span class="grow">入库 <b class="n">{{ k.stored }}</b></span>
    </div>
    <div class="oee">
      <div class="head"><span>设备综合效率 OEE</span><b class="n">{{ pct(k.oee.oee) }}<small v-if="k.oee.oee != null"> %</small></b></div>
      <div v-for="[t, v] in oee" :key="t" class="o"><span>{{ t }}</span><div class="bar"><i :style="{ width: (v ?? 0) * 100 + '%' }" /></div><b class="n">{{ pct(v) }}</b></div>
    </div>
    <div class="foot dim"><span>运行时间<b class="n">{{ duration(k.run_time) }}</b></span><span>故障时间<b class="n">{{ duration(k.fault_time) }}</b></span><span>能耗 kWh<b class="n">{{ k.energy.toFixed(2) }}</b></span></div>
  </section>
</template>

<style scoped>
.big { display: grid; grid-template-columns: 1fr 1fr; gap: 8px 12px; }
.big label { display: block; font-size: 12px; color: var(--dim); line-height: 1.3; }
.big b { font-size: 27px; font-weight: 500; line-height: 1.15; }
.big small { color: var(--faint); margin-left: 4px; font-size: 12px; }
.split { display: flex; gap: 2px; height: 6px; margin: 10px 0 6px; }
.split i { min-width: 0; border-radius: 1px; }
.a { background: var(--accent); }
.b { background: var(--warn); }
.c { background: var(--fault); }
.legend { display: flex; gap: 12px; font-size: 12px; color: var(--dim); }
.legend i { display: inline-block; width: 8px; height: 8px; margin-right: 4px; border-radius: 1px; }
.legend b { color: var(--text); font-weight: 500; }
.legend .grow { margin-left: auto; }
.oee { margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--line); }
.head { display: flex; justify-content: space-between; align-items: baseline; }
.head b { font-size: 17px; font-weight: 500; }
.head small { font-size: 12px; color: var(--faint); }
.o { display: grid; grid-template-columns: 66px 1fr 38px; align-items: center; gap: 8px; font-size: 12px; color: var(--dim); line-height: 1.7; }
.o b { text-align: right; font-weight: 500; color: var(--text); }
.foot { display: grid; grid-template-columns: repeat(3, auto); justify-content: space-between; font-size: 12px; margin-top: 8px; line-height: 1.4; }
.foot b { display: block; font-size: 13px; font-weight: 500; color: var(--text); }
</style>
