<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { send } from '../api'
import { config, rawOf, status, tagsBy } from '../store'
import type { Tag } from '../types'

const q = ref('')
const dev = ref('')
const onlyForced = ref(false)
const edit = reactive<Record<string, number>>({})
const key = (t: Tag) => `${t.kind}:${t.name}`
const forced = (t: Tag) => key(t) in status.value!.force
const show = (list: Tag[]) => list.filter((t) => (!dev.value || t.device === dev.value) && (!onlyForced.value || forced(t)) && (!q.value || (t.addr + t.desc + t.name).toLowerCase().includes(q.value.toLowerCase())))
const cols = computed(() => [['DI', '数字量输入 %I'], ['DO', '数字量输出 %Q'], ['AI', '模拟量输入 %IW'], ['AO', '模拟量输出 %QW']].map(([k, n]) => ({ k: k as Tag['kind'], n, list: show(tagsBy.value[k as Tag['kind']]) })))
const count = computed(() => Object.keys(status.value!.force).length)
const force = (t: Tag, value: boolean | number | null) => send('/io/force', { tag: key(t), value })
const digits = (t: Tag) => (t.scale === 1 ? 0 : t.scale === 0.1 ? 1 : t.scale === 0.01 ? 2 : 3)
const clearAll = async () => { for (const k of Object.keys(status.value!.force)) await send('/io/force', { tag: k, value: null }, { quiet: true }) }
const SAFE = ['ESTOP_OK', 'DOOR_OK', 'DRIVE_PWR']
const applyAnalog = (t: Tag) => force(t, Math.round((edit[key(t)] ?? rawOf(t.kind, t.name) * t.scale) / t.scale))
</script>

<template>
  <div class="io">
    <div class="tb">
      <input v-model="q" placeholder="搜索地址或名称" aria-label="搜索变量" />
      <select v-model="dev" aria-label="设备筛选"><option value="">全部设备</option><option v-for="d in config!.devices" :key="d.id" :value="d.id">{{ d.name }}</option></select>
      <label><input v-model="onlyForced" type="checkbox" /> 仅显示强制变量</label>
      <span v-if="count" class="warn">{{ count }} 个变量处于强制状态</span>
      <button v-if="count" class="btn sm" @click="clearAll">取消全部强制</button>
    </div>
    <div class="cols">
      <div v-for="c in cols" :key="c.k" class="col">
        <h4>{{ c.n }}<span class="n">{{ c.list.length }}</span></h4>
        <div class="list">
          <div v-for="t in c.list" :key="t.name" class="row" :class="{ f: forced(t) }" :title="t.name">
            <span class="n faint">{{ t.addr }}</span><span class="d">{{ t.desc }}</span>
            <template v-if="c.k === 'DI' || c.k === 'DO'">
              <span v-if="!SAFE.includes(t.name)" class="act"><button @click="force(t, true)">置 1</button><button @click="force(t, false)">置 0</button><button v-if="forced(t)" @click="force(t, null)">取消</button></span>
              <span v-else class="act safe">安全信号</span>
              <b class="v n" :class="{ on: rawOf(t.kind, t.name) }">{{ rawOf(t.kind, t.name) }}</b>
            </template>
            <template v-else>
              <span class="act"><input v-model.number="edit[key(t)]" type="number" :placeholder="(rawOf(t.kind, t.name) * t.scale).toFixed(digits(t))" @keydown.enter="applyAnalog(t)" /><button @click="applyAnalog(t)">强制</button><button v-if="forced(t)" @click="force(t, null)">取消</button></span>
              <b class="a n">{{ (rawOf(t.kind, t.name) * t.scale).toFixed(digits(t)) }}<small>{{ t.unit }}</small></b>
            </template>
          </div>
          <div v-if="!c.list.length" class="empty">无匹配变量</div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.io { height: 100%; display: flex; flex-direction: column; }
.tb { display: flex; align-items: center; gap: 12px; padding: 6px 12px; font-size: 12px; }
.tb input:not([type='checkbox']) { width: 180px; }
.tb label { display: flex; align-items: center; gap: 5px; color: var(--dim); }
.tb input[type='checkbox'] { accent-color: var(--accent); height: auto; }
.cols { flex: 1; min-height: 0; display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); border-top: 1px solid var(--line); }
.col { min-height: 0; display: flex; flex-direction: column; border-right: 1px solid var(--line); }
.col:last-child { border-right: 0; }
h4 { margin: 0; padding: 5px 12px; font-size: 12px; font-weight: 600; display: flex; justify-content: space-between; background: #1c2023; }
h4 span { color: var(--faint); font-weight: 400; }
.list { overflow-y: auto; flex: 1; }
.row { position: relative; display: grid; grid-template-columns: 56px 1fr auto; gap: 6px; align-items: center; padding: 2px 10px 2px 12px; font-size: 12px; min-height: 26px; }
.row:hover { background: #282d31; }
.row.f { background: #3a311b; }
.d { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.v { width: 22px; text-align: center; border-radius: 2px; background: #14171a; color: var(--faint); font-weight: 500; }
.v.on { background: #226a5f; color: #e8fffa; }
.a { font-weight: 500; font-size: 13px; }
.a small { color: var(--faint); margin-left: 3px; }
.act { position: absolute; right: 38px; display: none; gap: 4px; background: #282d31; padding-left: 8px; }
.row:hover .act, .row:focus-within .act { display: flex; }
.row:has(.a) .act { right: 0; padding-right: 10px; }
.act button { height: 21px; border: 1px solid #535e65; background: var(--raised); border-radius: 2px; cursor: pointer; font-size: 11px; padding: 0 6px; }
.act button:hover { border-color: var(--accent); }
.act input { width: 74px; height: 21px; font-size: 12px; }
.safe { color: var(--faint); }
@media (max-width: 1020px) { .cols { grid-template-columns: 1fr 1fr; overflow: auto; } }
@media (max-width: 760px), (max-height: 500px) and (pointer: coarse) { .tb { flex-wrap: wrap; gap: 6px 10px; } .tb input:not([type='checkbox']) { width: 130px; } .tb select { flex: 1; } .cols { display: block; } .col { border-right: 0; } .list { overflow: visible; } .row { min-height: 36px; } .act button { height: 30px; font-size: 13px; padding: 0 10px; } .act input { height: 30px !important; } }
</style>
