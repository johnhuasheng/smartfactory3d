<script setup lang="ts">
import { computed, onMounted, watch } from 'vue'
import { toasts } from './api'
import BottomDock from './components/BottomDock.vue'
import BootPanel from './components/BootPanel.vue'
import ControlPanel from './components/ControlPanel.vue'
import DetailPanel from './components/DetailPanel.vue'
import DeviceDetail from './components/DeviceDetail.vue'
import DeviceList from './components/DeviceList.vue'
import FaultPanel from './components/FaultPanel.vue'
import KpiPanel from './components/KpiPanel.vue'
import StationFlow from './components/StationFlow.vue'
import TopBar from './components/TopBar.vue'
import Viewport from './components/Viewport.vue'
import { config, init, mobile, online, selected, status, ui } from './store'

onMounted(init)
const PAGES = [['kpi', '指标'], ['device', '设备'], ['fault', '故障'], ['data', '数据']] as const
const alarms = computed(() => status.value?.alarms.length ?? 0)
watch(selected, (id) => { if (id && mobile.value) ui.page = 'device' })
</script>

<template>
  <div v-if="config && mobile" class="handset" :class="{ data: status && ui.page === 'data' }">
    <TopBar v-if="status" /><header v-else class="topbar wait"><strong>SmartFactory 3D</strong></header>
    <Viewport />
    <div v-if="!status" class="panel"><BootPanel /></div>
    <div v-else class="panel">
      <ControlPanel compact />
      <div class="page" :class="{ fill: ui.page === 'data' }">
        <template v-if="ui.page === 'kpi'"><KpiPanel /><StationFlow /></template>
        <template v-else-if="ui.page === 'device'"><DeviceDetail v-if="selected" /><DeviceList v-else /></template>
        <FaultPanel v-else-if="ui.page === 'fault'" />
        <BottomDock v-else />
      </div>
      <nav><button v-for="[id, name] in PAGES" :key="id" :class="{ on: ui.page === id }" @click="ui.page = id">{{ name }}<b v-if="id === 'fault' && status.faults.length" class="n">{{ status.faults.length }}</b><b v-if="id === 'data' && alarms" class="n">{{ alarms }}</b></button></nav>
    </div>
    <div v-if="status && !online" class="offline">与后端的连接已断开，正在重新连接…</div>
  </div>
  <div v-else-if="config" class="app">
    <TopBar v-if="status" /><header v-else class="topbar wait"><strong>SmartFactory 3D</strong></header>
    <aside class="side left">
      <template v-if="status"><KpiPanel /><StationFlow /><DeviceList /></template>
    </aside>
    <main class="center">
      <Viewport />
      <BottomDock v-if="status" />
      <div v-else class="starting"><BootPanel /></div>
    </main>
    <aside class="side right">
      <template v-if="status"><ControlPanel /><DetailPanel /></template>
    </aside>
    <div v-if="status && !online" class="offline">与后端的连接已断开，正在重新连接…</div>
  </div>
  <BootPanel v-else />
  <div class="toasts" aria-live="polite">
    <div v-for="t in toasts" :key="t.id" class="toast" :class="{ bad: !t.ok }">{{ t.text }}</div>
  </div>
</template>

<style scoped>
.app {
  height: 100%; display: grid; gap: 1px; background: var(--line);
  grid-template: 50px minmax(0, 1fr) / 292px minmax(0, 1fr) 324px;
  grid-template-areas: 'top top top' 'left center right';
}
.app > :deep(.topbar) { grid-area: top; }
.side { background: var(--panel); min-height: 0; display: flex; flex-direction: column; overflow-y: auto; }
.left { grid-area: left; }
.right { grid-area: right; }
.center { grid-area: center; min-width: 0; min-height: 0; display: flex; flex-direction: column; background: var(--bg); }
.topbar.wait { grid-area: top; background: var(--panel); display: flex; align-items: center; padding: 0 16px; min-height: 48px; font-size: 15px; }
.handset .topbar.wait { grid-area: auto; min-height: 70px; }
.starting { flex: none; height: 312px; background: var(--panel); border-top: 1px solid var(--line); }
@media (max-height: 820px) { .starting { height: 262px; } }
.offline { position: fixed; top: 58px; left: 50%; transform: translateX(-50%); background: #5a2820; border: 1px solid var(--fault); padding: 6px 16px; border-radius: 3px; z-index: 30; }
.toasts { position: fixed; top: 102px; right: 336px; display: flex; flex-direction: column; gap: 6px; z-index: 40; max-width: 420px; pointer-events: none; }
.toast { background: #283b39; border: 1px solid #3a736c; border-left: 3px solid var(--accent); padding: 8px 14px; border-radius: 3px; }
.toast.bad { background: #43271f; border-color: #8b4a3f; border-left-color: var(--fault); }
@media (max-width: 1500px) {
  .app { grid-template-columns: 262px minmax(0, 1fr) 298px; }
  .toasts { right: 310px; }
}
@media (max-width: 1020px) {
  .app { display: block; height: 100%; overflow-y: auto; }
  .center { height: 92vh; }
  .side { overflow: visible; border-top: 1px solid var(--line); }
  .toasts { right: 12px; left: 12px; }
}
.handset { height: 100dvh; display: grid; gap: 1px; background: var(--line); grid-template: auto 36dvh minmax(0, 1fr) / minmax(0, 1fr); }
.handset.data { grid-template-rows: auto 23dvh minmax(0, 1fr); }
.handset.data > :deep(.vp .end) { display: none; }
.panel { display: flex; flex-direction: column; min-height: 0; min-width: 0; background: var(--panel); }
.page { flex: 1; min-height: 0; overflow-y: auto; }
.page.fill { display: flex; flex-direction: column; overflow: hidden; }
.page.fill > :deep(.dock) { flex: 1; height: auto; border-top: 0; }
.handset nav { flex: none; display: grid; grid-template-columns: repeat(4, 1fr); border-top: 1px solid var(--line); }
.handset nav button { height: 46px; border: 0; border-top: 2px solid transparent; background: none; color: var(--dim); font-size: 14px; }
.handset nav button.on { color: var(--text); font-weight: 600; border-top-color: var(--accent); }
.handset nav b { margin-left: 5px; background: #6b4a1e; color: #ffe3ad; border-radius: 8px; padding: 0 6px; font-size: 11px; }
@media (max-height: 500px) {
  .handset, .handset.data { grid-template: auto minmax(0, 1fr) / minmax(0, 1fr) minmax(0, 1fr); }
  .handset > :deep(.topbar) { grid-column: 1 / -1; }
  .handset .topbar.wait { min-height: 42px; }
}
</style>
