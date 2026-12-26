<script setup lang="ts">
import { computed, onActivated, reactive, ref, shallowRef } from 'vue'
import { get, send } from '../api'
import { dateTime, maint, selected, status } from '../store'
import type { MaintItem } from '../types'

type Log = { id: number; ts: number; item: string; used: number; note: string; device_name: string; text: string; unit: string }
const logs = shallowRef<Log[]>([])
const load = async () => { try { logs.value = await get<Log[]>('/maintenance/log') } catch { /* 断线 */ } }
onActivated(load)

const STATE = { ok: '正常', soon: '即将到期', due: '已到期' }
const rows = computed(() => [...maint.value].sort((a, b) => b.ratio - a.ratio))
const running = computed(() => ['run', 'stopping', 'resetting'].includes(status.value!.state))
const cur = ref('')
const note = ref('')
const edit = reactive<Record<string, number | string>>({})
const val = (m: MaintItem) => (m.unit === '次' ? Math.round(m.used).toLocaleString() : m.used.toFixed(m.used < 10 ? 2 : 1))
const left = (m: MaintItem) => (m.state === 'due' ? '—' : m.hours_left == null ? '生产 10 分钟后推算' : m.hours_left > 999 ? `约 ${Math.round(m.hours_left / 24)} 天` : `约 ${m.hours_left < 10 ? m.hours_left.toFixed(1) : Math.round(m.hours_left)} 小时`)

async function done(m: MaintItem) {
  if (cur.value !== m.id) { cur.value = m.id; note.value = ''; return }
  if (await send(`/maintenance/${m.id}/done`, { note: note.value })) { cur.value = ''; setTimeout(load, 300) }
}
async function setInterval_(m: MaintItem) {
  const v = Number(edit[m.id])
  if (edit[m.id] === undefined || edit[m.id] === '' || v === m.interval) { delete edit[m.id]; return }
  await send(`/maintenance/${m.id}/interval`, { interval: v }, { method: 'PUT' })
  delete edit[m.id]
}
</script>

<template>
  <div class="wrap">
    <div class="sc">
      <table class="tbl"><thead><tr><th>设备</th><th>保养内容</th><th>计量依据</th><th>已用</th><th>周期</th><th>状态</th><th>按当前节奏剩余</th><th>上次保养</th><th>操作</th></tr></thead>
        <tbody><tr v-for="m in rows" :key="m.id" :title="`计量依据：${m.basis}；上次保养：${m.last ? dateTime(m.last) : '尚未保养'}`" :class="{ due: m.state === 'due' }">
          <td><button class="link" @click="selected = m.device">{{ m.device_name }}</button></td><td>{{ m.text }}</td><td class="dim">{{ m.basis }}</td>
          <td class="use"><b class="n">{{ val(m) }}</b><small>{{ m.unit }}</small><div class="bar"><i :class="m.state" :style="{ width: Math.min(100, m.ratio * 100) + '%' }" /></div></td>
          <td class="iv"><input :value="edit[m.id] ?? m.interval" type="number" class="n" :aria-label="m.text + '周期'" @input="edit[m.id] = ($event.target as HTMLInputElement).value" @change="setInterval_(m)" /><small>{{ m.unit }}</small></td>
          <td :class="{ warn: m.state !== 'ok' }">{{ STATE[m.state] }}</td><td class="n dim">{{ left(m) }}</td><td class="n dim">{{ m.last ? dateTime(m.last) : '尚未保养' }}</td>
          <td class="op"><template v-if="cur === m.id"><input v-model="note" maxlength="60" placeholder="备注，可选" aria-label="保养备注" @keydown.enter="done(m)" /><button class="btn sm primary" @click="done(m)">确认完成</button><button class="btn sm" @click="cur = ''">取消</button></template>
            <button v-else class="btn sm" :disabled="running" :title="running ? '产线运行中不能保养，请先停止' : ''" @click="done(m)">登记保养</button></td>
        </tr></tbody></table>
    </div>
    <div class="his">
      <div class="sec-h"><span>保养记录</span><span>{{ running ? '产线停止后可登记' : `共 ${logs.length} 条` }}</span></div>
      <div v-for="l in logs" :key="l.id" class="h"><div><b>{{ l.device_name }}</b><span class="n faint">{{ dateTime(l.ts) }}</span></div><p>{{ l.text }}，已用 {{ l.unit === '次' ? Math.round(l.used).toLocaleString() : l.used.toFixed(2) }} {{ l.unit }}<template v-if="l.note">。{{ l.note }}</template></p></div>
      <div v-if="!logs.length" class="empty">还没有保养记录</div>
    </div>
  </div>
</template>

<style scoped>
.wrap { display: grid; grid-template-columns: minmax(0, 1fr) 270px; height: 100%; }
.sc { overflow: auto; }
.his { border-left: 1px solid var(--line); padding: 8px 12px; overflow: auto; }
.tbl td, .tbl th { padding-left: 9px; padding-right: 9px; }
tr.due { background: #302a1c; }
small { color: var(--faint); margin-left: 4px; font-size: 11px; }
.link { border: 0; background: none; padding: 0; cursor: pointer; }
.link:hover { color: var(--accent); text-decoration: underline; }
.use { width: 110px; line-height: 1.3; }
.use b { font-weight: 500; }
.use .bar { height: 4px; margin-top: 2px; min-width: 92px; }
.bar i.soon, .bar i.due { background: var(--warn); }
.iv input { width: 72px; height: 24px; text-align: right; appearance: textfield; -moz-appearance: textfield; }
.iv input::-webkit-inner-spin-button { display: none; }
.tbl th:last-child, .op { position: sticky; right: 0; background: var(--panel); text-align: right; }
.tbl th:last-child { z-index: 2; }
tr:hover .op { background: #262b2f; }
tr.due .op { background: #302a1c; }
.op input { width: 120px; height: 24px; margin-right: 6px; }
.op .btn + .btn { margin-left: 6px; }
.h { border-top: 1px solid #2a3034; padding: 5px 0; font-size: 12px; }
.h div { display: flex; justify-content: space-between; }
.h b { font-weight: 500; }
.h p { margin: 0; color: var(--dim); }
@media (min-width: 761px) and (max-width: 1750px) { .tbl :is(th, td):is(:nth-child(3), :nth-child(8)) { display: none; } .wrap { grid-template-columns: minmax(0, 1fr) 220px; } }
@media (min-width: 761px) and (max-width: 1500px) { .tbl :is(th, td):nth-child(7) { display: none; } }
@media (min-width: 761px) and (max-width: 1420px) { .tbl :is(th, td):nth-child(6) { display: none; } }
@media (max-width: 1020px) { .wrap { grid-template-columns: minmax(0, 1fr); grid-auto-rows: max-content; overflow: auto; } .his { border-left: 0; border-top: 1px solid var(--line); } }
@media (max-width: 760px), (max-height: 500px) and (pointer: coarse) {
  .tbl, .tbl tbody { display: block; }
  .tbl thead { display: none; }
  .tbl tr { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 2px 10px; padding: 9px 12px; border-bottom: 1px solid var(--line); }
  .tbl td { padding: 0; border: 0; white-space: normal; }
  .tbl td:nth-child(1) { font-weight: 600; }
  .tbl td:nth-child(2) { grid-column: 1 / -1; grid-row: 2; }
  .tbl td:nth-child(3) { grid-row: 3; align-self: end; }
  .tbl td:nth-child(4) { grid-row: 4; width: auto; }
  .tbl td:nth-child(5) { grid-row: 3 / 5; grid-column: 2; align-self: center; }
  .tbl td:nth-child(6) { grid-row: 1; grid-column: 2; text-align: right; }
  .tbl td:nth-child(7)::before { content: '剩余'; margin-right: 6px; }
  .tbl td:nth-child(8) { display: none; }
  .tbl td:nth-child(9) { grid-column: 2; text-align: right; }
  .op { position: static; background: none; }
  .tbl td.op:has(input) { grid-column: 1 / -1; display: flex; }
  .op input { flex: 1; }
}
</style>
