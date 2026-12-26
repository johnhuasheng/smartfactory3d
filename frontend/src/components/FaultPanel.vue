<script setup lang="ts">
import { send } from '../api'
import { config, deviceName, status } from '../store'

const on = (id: string) => status.value!.faults.includes(id)
</script>

<template>
  <section class="sec last">
    <p class="dim tip">故障作用于虚拟设备本身，PLC 只能通过 I/O 信号发现异常。恢复步骤：排除故障、复位、启动。</p>
    <div v-for="f in config!.faults" :key="f.id" class="f" :class="{ on: on(f.id) }">
      <div><b>{{ f.name }}</b><span>{{ deviceName(f.device) }}，{{ f.effect }}</span></div>
      <button class="btn sm" :class="on(f.id) ? 'primary' : 'danger'" @click="send('/faults', { id: f.id, on: !on(f.id) })">{{ on(f.id) ? '排除' : '注入' }}</button>
    </div>
  </section>
</template>

<style scoped>
.last { border-bottom: 0; }
.tip { margin: 0 0 8px; font-size: 12px; }
.f { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 7px 0 7px 8px; border-top: 1px solid #2c3236; border-left: 2px solid transparent; }
.f.on { border-left-color: var(--fault); background: #33241f; padding-right: 8px; }
.f b { font-weight: 500; display: block; }
.f span { font-size: 12px; color: var(--dim); line-height: 1.4; display: block; }
</style>
