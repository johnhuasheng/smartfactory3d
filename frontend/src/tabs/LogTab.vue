<script setup lang="ts">
import { computed, ref } from 'vue'
import { dateTime, logs } from '../store'

const kind = ref('')
const rows = computed(() => logs.value.filter((l) => !kind.value || l.kind === kind.value))
</script>

<template>
  <div class="w">
    <div class="tb"><div class="seg"><button :class="{ on: !kind }" @click="kind = ''">全部</button><button :class="{ on: kind === 'operate' }" @click="kind = 'operate'">人员操作</button><button :class="{ on: kind === 'event' }" @click="kind = 'event'">系统事件</button></div></div>
    <div class="sc"><table class="tbl"><thead><tr><th style="width: 130px">时间</th><th style="width: 90px">类型</th><th>内容</th></tr></thead>
      <tbody><tr v-for="(l, i) in rows" :key="l.ts + '-' + i"><td class="n">{{ dateTime(l.ts) }}</td><td class="dim">{{ l.kind === 'operate' ? '人员操作' : '系统事件' }}</td><td>{{ l.text }}</td></tr></tbody></table>
      <div v-if="!rows.length" class="empty">没有日志</div></div>
  </div>
</template>

<style scoped>
.w { height: 100%; display: flex; flex-direction: column; }
.tb { padding: 6px 10px; }
.sc { flex: 1; overflow: auto; }
</style>
