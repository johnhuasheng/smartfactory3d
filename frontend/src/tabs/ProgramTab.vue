<script setup lang="ts">
import { computed } from 'vue'
import { config, selected, status } from '../store'

const s = computed(() => status.value!)
const plc = computed(() => s.value.plc)
const ready = computed(() => plc.value.start.every((c) => c[1]))
const ratio = (v: number, max: number) => (max > 0 ? Math.min(100, (v / max) * 100) : 0) + '%'
</script>

<template>
  <div class="prog">
    <section class="sfc">
      <h4>工站顺序控制<span>高亮为当前步，下方为进入下一步的联锁条件</span></h4>
      <div v-for="x in s.stations" :key="x.name" class="st">
        <button class="name" @click="selected = x.name"><b>{{ x.title }}</b><span class="n">{{ x.t < 1000 ? x.t.toFixed(1) + ' s' : '超过 1000 s' }}</span></button>
        <div class="flow">
          <ol><li v-for="(t, i) in config!.steps[x.name]" :key="i" :class="{ on: i === x.step }" :aria-current="i === x.step ? 'step' : undefined"><i class="n">{{ i }}</i>{{ t }}</li></ol>
          <ul v-if="x.conds.length" class="conds"><li v-for="[t, ok] in x.conds" :key="t" :class="{ ok }"><i>{{ ok ? '✓' : '✕' }}</i>{{ t }}</li></ul>
        </div>
      </div>
    </section>
    <section class="side">
      <h4>启动联锁<span :class="ready ? 'ok' : 'warn'">{{ ready ? '条件满足' : '条件不满足' }}</span></h4>
      <ul class="conds pad"><li v-for="[t, ok] in plc.start" :key="t" :class="{ ok }"><i>{{ ok ? '✓' : '✕' }}</i>{{ t }}</li></ul>
      <h4>定时器<span>当前值 / 设定值（s）</span></h4>
      <div v-for="[t, v, pt] in plc.timers" :key="t" class="row" :class="{ off: !pt }"><span>{{ t }}</span><b class="n">{{ pt ? `${v.toFixed(1)} / ${pt.toFixed(1)}` : '未计时' }}</b><div class="bar"><i :class="{ hot: v > pt * 0.8 }" :style="{ width: ratio(v, pt) }" /></div></div>
      <h4>计数器<span>当前值 / 设定值</span></h4>
      <div v-for="[t, v, pv] in plc.counters" :key="t" class="row"><span>{{ t }}</span><b class="n">{{ v }} / {{ pv }}</b><div class="bar"><i :style="{ width: ratio(v, pv) }" /></div></div>
    </section>
  </div>
</template>

<style scoped>
.prog { height: 100%; display: grid; grid-template-columns: minmax(0, 1fr) 340px; }
section { overflow-y: auto; min-width: 0; }
.side { border-left: 1px solid var(--line); }
h4 { position: sticky; top: 0; z-index: 1; margin: 0; padding: 5px 12px; font-size: 12px; font-weight: 600; display: flex; justify-content: space-between; gap: 10px; background: #1c2023; }
h4 span { font-weight: 400; color: var(--faint); }
h4 span.ok { color: var(--ok); }
h4 span.warn { color: var(--warn); }
.st { display: grid; grid-template-columns: 84px minmax(0, 1fr); border-bottom: 1px solid #2a3034; }
.name { border: 0; background: none; padding: 7px 4px 7px 12px; text-align: left; cursor: pointer; display: flex; flex-direction: column; justify-content: flex-start; line-height: 1.4; }
.name:hover b { color: var(--accent); }
.name b { font-weight: 600; }
.name span { color: var(--dim); font-size: 12px; }
.flow { padding: 6px 10px; }
ol, ul { list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; gap: 4px; font-size: 12px; }
ol li { padding: 1px 9px 1px 6px; border: 1px solid #3c454b; border-radius: 2px; color: var(--dim); }
ol li i { font-style: normal; color: var(--faint); margin-right: 5px; }
ol li.on { background: var(--accent-bg); border-color: var(--accent); color: #d9f4f0; }
ol li.on i { color: #8fcfc7; }
.conds { gap: 2px 14px; margin-top: 5px; }
.conds.pad { margin: 0; padding: 7px 12px; }
.conds li { color: #e5c581; }
.conds li i { font-style: normal; margin-right: 4px; }
.conds li.ok { color: var(--dim); }
.conds li.ok i { color: var(--ok); }
.row { display: grid; grid-template-columns: 1fr auto; gap: 2px 10px; padding: 4px 12px; font-size: 12px; }
.row b { font-weight: 500; }
.row.off b { color: var(--faint); }
.row .bar { grid-column: 1 / -1; height: 3px; }
.row .bar i.hot { background: var(--warn); }
@media (max-width: 1020px) { .prog { display: block; overflow-y: auto; } section { overflow: visible; } .side { border-left: 0; } }
</style>
