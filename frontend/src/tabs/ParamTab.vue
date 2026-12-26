<script setup lang="ts">
import { computed, reactive, watch } from 'vue'
import { send, toast } from '../api'
import { params } from '../store'
import type { Param } from '../types'

const draft = reactive<Record<string, number>>({})
const groups = computed(() => { const g = new Map<string, Param[]>(); for (const p of params.value) g.set(p.group, [...(g.get(p.group) ?? []), p]); return [...g] })
// 服务端值变化时同步未编辑的输入框
let base: Record<string, number> = {}
watch(params, (list) => { for (const p of list) if (draft[p.key] === undefined || draft[p.key] === base[p.key]) draft[p.key] = p.value; base = Object.fromEntries(list.map((p) => [p.key, p.value])) }, { immediate: true })
const dirty = computed(() => params.value.filter((p) => draft[p.key] !== p.value))
const bad = (p: Param) => typeof draft[p.key] !== 'number' || draft[p.key] < p.min || draft[p.key] > p.max
async function save() {
  const b = dirty.value.find(bad)
  if (b) return toast(`${b.label}应在 ${b.min} 到 ${b.max} 之间`, false)
  await send('/params', Object.fromEntries(dirty.value.map((p) => [p.key, draft[p.key]])))
}
const undo = () => { for (const p of params.value) draft[p.key] = p.value }
const defaults = () => { for (const p of params.value) draft[p.key] = p.default }
</script>

<template>
  <div class="p">
    <div class="tb"><span class="dim">{{ dirty.length ? `${dirty.length} 项修改尚未保存` : '修改后点击保存，下一个扫描周期生效' }}</span>
      <button class="btn sm" @click="defaults">填入默认值</button><button class="btn sm" :disabled="!dirty.length" @click="undo">放弃修改</button><button class="btn sm primary" :disabled="!dirty.length" @click="save">保存参数</button></div>
    <div class="g"><div class="c">
      <section v-for="[n, list] in groups" :key="n"><h4>{{ n }}</h4>
        <label v-for="p in list" :key="p.key" :class="{ d: draft[p.key] !== p.value, bad: bad(p) }" :title="`${p.desc}。范围 ${p.min} 到 ${p.max}`"><span>{{ p.label }}<small>{{ p.desc }}</small></span>
          <select v-if="p.key === 'store_mode'" v-model="draft[p.key]"><option :value="0">最短行程</option><option :value="1">低层优先</option></select>
          <select v-else-if="p.key === 'auto_supply'" v-model="draft[p.key]"><option :value="1">自动</option><option :value="0">人工</option></select>
          <select v-else-if="p.key === 'cold_comp' || p.key === 'wear_comp'" v-model="draft[p.key]"><option :value="1">投入</option><option :value="0">关闭</option></select>
          <template v-else><input v-model.number="draft[p.key]" type="number" class="n" :min="p.min" :max="p.max" :step="p.step" @keydown.enter="save" /><em>{{ p.unit }}</em></template></label>
      </section>
    </div></div>
  </div>
</template>

<style scoped>
.p { height: 100%; display: flex; flex-direction: column; }
.tb { display: flex; gap: 8px; align-items: center; padding: 6px 14px; border-bottom: 1px solid var(--line); }
.tb .dim { margin-right: auto; font-size: 12px; }
.g { flex: 1; overflow: auto; padding: 8px 14px; }
.c { columns: 4 290px; column-gap: 26px; }
section { margin: 0 0 10px; break-inside: avoid; }
h4 { font-size: 13px; font-weight: 600; margin: 0 0 4px; }
label { display: grid; grid-template-columns: 1fr 84px 30px; gap: 8px; align-items: center; padding: 3px 0; border-top: 1px solid #2a3034; }
label span { min-width: 0; }
label small { display: block; color: var(--faint); font-size: 11px; line-height: 1.3; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
label input { text-align: right; width: 84px; height: 25px; }
label select { grid-column: 2 / 4; height: 25px; }
label em { font-style: normal; color: var(--faint); font-size: 12px; }
label.d input, label.d select { border-color: var(--accent); }
label.bad input { border-color: var(--fault); }
</style>
