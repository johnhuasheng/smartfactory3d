<script setup lang="ts">
import { onActivated, onDeactivated, ref, shallowRef, watch } from 'vue'
import { get, send } from '../api'
import ExportButton from '../components/ExportButton.vue'
import { dateTime, deviceName, selected, status } from '../store'

type A = { id: number; code: string; level: string; device: string; device_name: string; text: string; hint: string; raised: number; cleared: number | null; acked: number | null }
const level = ref('')
const rows = shallowRef<A[]>([])
let active = false
const load = async () => { try { rows.value = await get<A[]>(`/alarms?limit=200&level=${level.value}`) } catch { /* 断线 */ } }
// 当前报警集合或确认状态变化时刷新历史
watch(() => status.value?.alarms.map((a) => a.code + a.acked).join(), () => active && setTimeout(load, 250))
watch(level, load)
onActivated(() => { active = true; load() })
onDeactivated(() => { active = false })
const last = (r: A) => (r.cleared ? (r.cleared - r.raised).toFixed(1) + ' s' : '持续中')
</script>

<template>
  <div class="wrap">
    <div class="cur">
      <div class="sec-h"><span>当前报警</span><button class="btn sm" :disabled="!status!.alarms.some((a) => !a.acked)" @click="send('/alarms/ack')">全部确认</button></div>
      <div v-if="!status!.alarms.length" class="empty">当前没有报警</div>
      <div v-for="a in status!.alarms" :key="a.code" class="a" :class="a.level">
        <div class="l"><b>{{ a.code }}</b><span>{{ a.text }}</span></div>
        <p>{{ a.hint }}</p>
        <div class="b"><button class="btn sm" @click="selected = a.device">{{ deviceName(a.device) }}</button><span class="n faint">{{ dateTime(a.raised) }}</span>
          <button v-if="!a.acked" class="btn sm" @click="send('/alarms/ack?code=' + a.code)">确认</button><span v-else class="faint">已确认</span></div>
      </div>
    </div>
    <div class="his">
      <div class="tb"><div class="seg"><button :class="{ on: !level }" @click="level = ''">全部</button><button :class="{ on: level === 'fault' }" @click="level = 'fault'">故障</button><button :class="{ on: level === 'warn' }" @click="level = 'warn'">警告</button></div>
        <ExportButton url="/export/alarms.csv" /></div>
      <div class="sc">
        <table class="tbl"><thead><tr><th>发生时间</th><th>代码</th><th>级别</th><th>设备</th><th>报警内容</th><th>清除时间</th><th class="r">持续</th><th>确认时间</th></tr></thead>
          <tbody><tr v-for="r in rows" :key="r.id"><td class="n">{{ dateTime(r.raised) }}</td><td class="n">{{ r.code }}</td><td :class="r.level">{{ r.level === 'fault' ? '故障' : '警告' }}</td><td>{{ r.device_name }}</td><td>{{ r.text }}</td><td class="n">{{ dateTime(r.cleared) }}</td><td class="n r">{{ last(r) }}</td><td class="n">{{ dateTime(r.acked) }}</td></tr></tbody></table>
        <div v-if="!rows.length" class="empty">没有报警记录</div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.wrap { display: grid; grid-template-columns: 330px 1fr; height: 100%; }
.cur { border-right: 1px solid var(--line); padding: 8px 12px; overflow: auto; }
.a { border-left: 2px solid var(--warn); background: #2b2a22; padding: 6px 10px; margin-bottom: 6px; }
.a.fault { border-left-color: var(--fault); background: #34241f; color: inherit; }
.a.warn { color: inherit; }
.l { display: flex; gap: 8px; }
.a p { margin: 0 0 4px; font-size: 12px; color: var(--dim); }
.b { display: flex; align-items: center; gap: 8px; font-size: 12px; }
.b > :nth-child(2) { margin-right: auto; }
.his { display: flex; flex-direction: column; min-height: 0; min-width: 0; }
.tb { display: flex; justify-content: space-between; align-items: center; padding: 6px 10px; }
.sc { overflow: auto; flex: 1; }
@media (max-width: 1020px) { .wrap { grid-template-columns: minmax(0, 1fr); grid-auto-rows: max-content; overflow: auto; } }
</style>
