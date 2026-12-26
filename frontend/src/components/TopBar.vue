<script setup lang="ts">
import { computed } from 'vue'
import { send } from '../api'
import { clock, config, mobile, online, openDock, productName, status } from '../store'

const s = computed(() => status.value!)
const level = computed(() => ({ run: 'run', stopping: 'run', fault: 'fault', estop: 'fault', resetting: 'warn' } as Record<string, string>)[s.value.state] ?? 'idle')
const faults = computed(() => s.value.alarms.filter((a) => a.level === 'fault').length)
const warns = computed(() => s.value.alarms.length - faults.value)
const openAlarms = () => openDock('alarm')
const drv = computed(() => s.value.sys.driver)
</script>

<template>
  <header class="topbar" :class="{ phone: mobile }">
    <div class="brand">
      <svg width="24" height="24" viewBox="0 0 32 32" aria-hidden="true"><path d="M4 27V14l8 5v-5l8 5V5h8v22z" fill="#34b3a6" /></svg>
      <div><strong>SmartFactory 3D</strong><span>智能工厂数字孪生系统</span></div>
    </div>
    <div class="state" :data-l="level">
      <i class="dot" :data-s="level" />{{ s.state_text }}<em>{{ s.mode === 'auto' ? '自动' : '手动' }}模式</em>
    </div>
    <div class="order" v-if="s.order">
      <div class="line"><span class="n">{{ s.order.no }}</span><span>{{ productName(s.order.product) }}</span>
        <span class="dim">合格 <b class="n">{{ s.order.good }}</b> / {{ s.order.qty }}</span></div>
      <div class="bar"><i :style="{ width: (s.order.good / s.order.qty) * 100 + '%' }" /></div>
    </div>
    <div class="order dim" v-else>当前没有执行中的生产任务</div>
    <span class="grow" />
    <button v-if="s.alarms.length" class="alarm" :class="{ warnonly: !faults }" @click="openAlarms">
      <template v-if="faults">故障 <b class="n">{{ faults }}</b></template>
      <template v-if="warns"> 警告 <b class="n">{{ warns }}</b></template>
    </button>
    <div class="kv"><span>I/O 驱动</span><b :class="drv.connected ? '' : 'fault'" :title="drv.detail">{{ drv.title }}</b></div>
    <div class="kv" title="扫描周期 / 程序实际执行时间"><span>PLC 扫描</span><b class="n">{{ s.sys.scan_ms }} ms · {{ s.sys.scan_us }} µs</b></div>
    <div class="kv"><span>仿真时钟</span><b class="n">{{ clock(s.now) }}</b></div>
    <div class="seg" role="group" aria-label="仿真倍速">
      <button v-for="k in config!.speeds" :key="k" :class="{ on: s.sys.speed === k }" class="n" @click="send('/sim/speed', { speed: k })">{{ k }}×</button>
    </div>
    <i class="dot" :data-s="online ? 'run' : 'fault'" :title="online ? '实时连接正常' : '连接断开'" />
  </header>
</template>

<style scoped>
.topbar { background: var(--panel); display: flex; align-items: center; gap: 18px; padding: 0 16px; white-space: nowrap; min-width: 0; }
.brand { display: flex; align-items: center; gap: 10px; }
.brand strong { display: block; font-size: 15px; line-height: 1.2; }
.brand span { font-size: 11px; color: var(--dim); display: block; line-height: 1.3; }
.state { display: flex; align-items: center; gap: 8px; height: 30px; padding: 0 12px; background: var(--raised); border-radius: 3px; font-size: 14px; font-weight: 600; margin-left: 8px; }
.state em { font-style: normal; font-weight: 400; font-size: 12px; color: var(--dim); border-left: 1px solid #4a5359; padding-left: 8px; }
.state[data-l='run'] { background: #1f3f30; }
.state[data-l='fault'] { background: #5a2820; }
.state[data-l='fault'] em, .state[data-l='run'] em { color: #c4d0cc; }
.order { width: 300px; }
.order .line { display: flex; gap: 10px; margin-bottom: 3px; font-size: 12px; }
.order .line .dim { margin-left: auto; }
.order b { color: var(--text); }
.grow { flex: 1; }
.kv { line-height: 1.3; }
.kv span { display: block; font-size: 11px; color: var(--faint); }
.kv b { font-weight: 500; font-size: 12.5px; }
.alarm { height: 28px; padding: 0 12px; border: 1px solid var(--fault); background: #5a2820; border-radius: 3px; cursor: pointer; }
.alarm.warnonly { border-color: #8a6b2c; background: #41351c; }
@media (max-width: 1700px) { .kv:nth-of-type(1) { display: none; } .topbar { gap: 14px; } .order { width: 240px; } }
@media (max-width: 1500px) { .brand span { display: none; } .kv { display: none; } }
@media (max-width: 1020px) { .topbar { flex-wrap: wrap; padding: 8px 12px; gap: 10px; } .order { width: 100%; order: 9; } }
.phone { flex-wrap: wrap; padding: 6px 10px; gap: 6px 8px; }
.phone .brand, .phone .kv, .phone > .dot { display: none; }
.phone .state { margin: 0; padding: 0 9px; }
.phone .order { width: 100%; order: 9; }
.phone .order.dim { font-size: 12px; }
.phone .seg button { padding: 0 9px; }
/* 横放的手机高度很小，任务进度与状态排在同一行 */
@media (max-height: 500px) { .phone { flex-wrap: nowrap; padding: 4px 10px; } .phone .order { width: 300px; order: 0; margin-left: 6px; } }
</style>
