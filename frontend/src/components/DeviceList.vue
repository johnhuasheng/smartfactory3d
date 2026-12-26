<script setup lang="ts">
import { config, devState, selected } from '../store'
</script>

<template>
  <section class="sec last">
    <div class="sec-h"><span>设备状态</span><span>点击查看详情</span></div>
    <button v-for="d in config!.devices" :key="d.id" class="row-btn" :class="{ sel: selected === d.id }" @click="selected = d.id">
      <i class="dot" :data-s="devState(d.id)[0]" /><span>{{ d.name }}</span><em :class="devState(d.id)[0]">{{ devState(d.id)[1] }}</em>
    </button>
  </section>
</template>

<style scoped>
.last { border-bottom: 0; }
.row-btn { display: flex; align-items: center; gap: 9px; width: 100%; padding: 3px 8px; border: 0; background: none; cursor: pointer; border-radius: 2px; text-align: left; }
.row-btn:hover { background: var(--raised); }
.row-btn.sel { background: var(--accent-bg); }
.row-btn span { white-space: nowrap; }
em { margin-left: auto; font-style: normal; font-size: 12px; color: var(--dim); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
em.fault { color: var(--fault); }
em.warn { color: var(--warn); }
.sel em { color: #c5dcd8; }
</style>
