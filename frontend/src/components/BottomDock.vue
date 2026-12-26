<script setup lang="ts">
import { type Component, computed, ref } from 'vue'
import { maint, mobile, status, ui } from '../store'
import AlarmTab from '../tabs/AlarmTab.vue'
import MaintTab from '../tabs/MaintTab.vue'
import IoTab from '../tabs/IoTab.vue'
import LogTab from '../tabs/LogTab.vue'
import OrderTab from '../tabs/OrderTab.vue'
import ParamTab from '../tabs/ParamTab.vue'
import ProgramTab from '../tabs/ProgramTab.vue'
import QualityTab from '../tabs/QualityTab.vue'
import ReportTab from '../tabs/ReportTab.vue'
import TrendTab from '../tabs/TrendTab.vue'
import WarehouseTab from '../tabs/WarehouseTab.vue'

const TABS: [string, string, Component][] = [
  ['trend', '趋势曲线', TrendTab], ['report', '生产报表', ReportTab], ['alarm', '报警记录', AlarmTab], ['io', 'I/O 监控', IoTab], ['program', '程序监视', ProgramTab], ['order', '生产任务', OrderTab],
  ['rack', '立体仓库', WarehouseTab], ['quality', '质量追溯', QualityTab], ['maint', '设备保养', MaintTab], ['param', '参数设置', ParamTab], ['log', '操作日志', LogTab],
]
const big = ref(false)
const cur = computed(() => TABS.find((t) => t[0] === ui.dock)![2])
const open = (id: string) => { ui.dock = id; ui.dockOpen = true }
const badge = (id: string) => (id === 'alarm' ? status.value!.alarms.length : id === 'maint' ? maint.value.filter((m) => m.state === 'due').length : 0)
</script>

<template>
  <div class="dock" :class="{ closed: !ui.dockOpen, big }">
    <nav>
      <button v-for="[id, name] in TABS" :key="id" :class="{ on: ui.dockOpen && ui.dock === id }" @click="open(id)">{{ name }}<b v-if="badge(id)" class="n">{{ badge(id) }}</b></button>
      <span />
      <button v-if="ui.dockOpen && !mobile" class="act" @click="big = !big">{{ big ? '还原' : '放大' }}</button>
      <button v-if="!mobile" class="act" @click="ui.dockOpen = !ui.dockOpen">{{ ui.dockOpen ? '收起' : '展开' }}</button>
    </nav>
    <div v-if="ui.dockOpen || mobile" class="body"><KeepAlive><component :is="cur" /></KeepAlive></div>
  </div>
</template>

<style scoped>
.dock { flex: none; height: 312px; background: var(--panel); border-top: 1px solid var(--line); display: flex; flex-direction: column; min-height: 0; }
.dock.big { height: 62%; }
.dock.closed { height: 37px; }
nav { display: flex; height: 36px; flex: none; border-bottom: 1px solid var(--line); padding: 0 6px; overflow-x: auto; }
nav span { flex: 1; }
nav button { border: 0; background: none; cursor: pointer; color: var(--dim); padding: 0 13px; border-bottom: 2px solid transparent; white-space: nowrap; }
nav button:hover { color: var(--text); }
nav button.on { color: var(--text); font-weight: 600; border-bottom-color: var(--accent); }
nav b { margin-left: 6px; background: #6b4a1e; color: #ffe3ad; border-radius: 8px; padding: 0 6px; font-size: 11px; }
nav .act { font-size: 12px; padding: 0 9px; }
.body { flex: 1; min-height: 0; }
@media (max-width: 1500px) { nav { padding: 0 2px; } nav button { padding: 0 9px; } nav .act { padding: 0 6px; } }
@media (max-height: 820px) { .dock { height: 262px; } }
</style>
