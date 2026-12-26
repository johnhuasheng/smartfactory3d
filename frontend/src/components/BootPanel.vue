<script setup lang="ts">
import { boot, wipe } from '../embed/client'
import { config } from '../store'
import { EMBED } from '../transport'
</script>

<template>
  <div class="boot">
    <strong v-if="!config">SmartFactory 3D</strong>
    <template v-if="EMBED && boot.error"><span class="fault">仿真程序没有启动：{{ boot.error }}</span><button class="btn" @click="wipe">清除本机数据并重试</button></template>
    <template v-else-if="EMBED"><span class="n">{{ boot.text }}</span><div class="bar"><i :style="{ width: boot.ratio * 100 + '%' }" /></div><small>{{ boot.cached ? '使用保存在本机的程序，无需重新下载' : '首次打开需要下载程序，之后会快很多' }}</small></template>
    <span v-else>正在连接仿真服务…</span>
  </div>
</template>

<style scoped>
.boot { height: 100%; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px; padding: 0 16px; color: var(--dim); text-align: center; }
.bar { width: 240px; margin: 6px 0; }
small { color: var(--faint); }
.btn { margin-top: 8px; }
strong { font-size: 20px; color: var(--text); }
</style>
