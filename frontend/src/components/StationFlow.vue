<script setup lang="ts">
import { computed } from 'vue'
import { selected, status } from '../store'

const s = computed(() => status.value!)
const busy = (n: string, step: number) => !(step === 0 || (n === 'cnc' && step === 5) || (n === 'vision' && step === 4) || (n === 'robot' && step === 2) || (n === 'tote' && (step === 3 || step === 4)))
</script>

<template>
  <section class="sec">
    <div class="sec-h"><span>工站流程</span><span>在制品 <b class="n">{{ s.wip }}</b> 件</span></div>
    <button v-for="x in s.stations" :key="x.name" class="st row-btn" :class="{ on: busy(x.name, x.step) }" @click="selected = x.name">
      <span class="t">{{ x.title }}</span><span class="d">{{ x.text }}</span><span class="n faint">{{ x.t < 1000 ? x.t.toFixed(1) + ' s' : '—' }}</span>
    </button>
  </section>
</template>

<style scoped>
.st { display: grid; grid-template-columns: 58px 1fr auto; gap: 8px; width: 100%; padding: 3px 8px; border: 0; border-left: 2px solid #4a5359; background: none; text-align: left; cursor: pointer; margin-bottom: 3px; line-height: 1.5; }
.st:hover { background: var(--raised); }
.st .t { color: var(--dim); }
.st.on { border-left-color: var(--accent); }
.st .d { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--dim); }
.st.on .d { color: var(--text); }
</style>
