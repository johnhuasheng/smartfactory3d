<script setup lang="ts">
import { ref, watch } from 'vue'
import { selected, status } from '../store'
import DeviceDetail from './DeviceDetail.vue'
import FaultPanel from './FaultPanel.vue'

const tab = ref<'device' | 'fault'>('device')
watch(selected, (v) => { if (v) tab.value = 'device' })
</script>

<template>
  <div class="tabs">
    <button :class="{ on: tab === 'device' }" @click="tab = 'device'">设备详情</button>
    <button :class="{ on: tab === 'fault' }" @click="tab = 'fault'">故障注入<b v-if="status!.faults.length" class="n">{{ status!.faults.length }}</b></button>
  </div>
  <DeviceDetail v-if="tab === 'device'" />
  <FaultPanel v-else />
</template>

<style scoped>
.tabs { display: flex; border-bottom: 1px solid var(--line); flex: none; }
.tabs button { flex: 1; height: 36px; border: 0; border-bottom: 2px solid transparent; background: none; cursor: pointer; color: var(--dim); }
.tabs button:hover { color: var(--text); }
.tabs button.on { color: var(--text); border-bottom-color: var(--accent); font-weight: 600; }
.tabs b { margin-left: 6px; background: var(--fault); color: #fff; border-radius: 8px; padding: 0 6px; font-size: 11px; }
</style>
