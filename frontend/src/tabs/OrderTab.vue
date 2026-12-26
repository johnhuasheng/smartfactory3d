<script setup lang="ts">
import { reactive } from 'vue'
import { send } from '../api'
import { config, dateTime, orders, productName } from '../store'
import type { Order } from '../types'

const form = reactive({ product: 1, qty: 20, priority: 5, note: '' })
const TEXT = { waiting: '排队', active: '生产中', paused: '已挂起', done: '已完成', cancelled: '已取消' }
const create = async () => { if (await send('/orders', { ...form })) form.note = '' }
const label = (o: Order) => (o.status === 'active' && o.closing ? '结单中' : TEXT[o.status])
const setPri = (o: Order, e: Event) => send(`/orders/${o.id}/priority`, { priority: Number((e.target as HTMLSelectElement).value) }, { method: 'PUT' })
</script>

<template>
  <div class="wrap">
    <form @submit.prevent="create">
      <div class="sec-h"><span>新建生产任务</span></div>
      <label>产品型号<select v-model="form.product"><option v-for="p in config!.products" :key="p.id" :value="p.id">{{ p.name }}</option></select></label>
      <div class="two"><label>计划数量（件）<input v-model.number="form.qty" type="number" min="1" max="999" required /></label>
        <label>优先级<select v-model="form.priority"><option v-for="n in 9" :key="n" :value="n">{{ n }}{{ n === 1 ? '（最高）' : n === 9 ? '（最低）' : '' }}</option></select></label></div>
      <label>备注<input v-model="form.note" maxlength="60" placeholder="可选" /></label>
      <button class="btn primary">创建任务</button>
    </form>
    <div class="sc">
      <table class="tbl"><thead><tr><th>任务号</th><th>产品型号</th><th>状态</th><th>完成进度</th><th class="r">合格 / 计划</th><th class="r">返修</th><th class="r">报废</th><th>优先级</th><th>开始</th><th>结束</th><th>备注</th><th>操作</th></tr></thead>
        <tbody><tr v-for="o in orders" :key="o.id" :class="{ act: o.status === 'active' }">
          <td class="n">{{ o.no }}</td><td>{{ productName(o.product) }}</td><td :class="{ ok: o.status === 'active', faint: o.status === 'done' || o.status === 'cancelled' }">{{ label(o) }}</td>
          <td><div class="bar pg"><i :style="{ width: Math.min(100, (o.good / o.qty) * 100) + '%' }" /></div></td>
          <td class="n r">{{ o.good }} / {{ o.qty }}</td><td class="n r">{{ o.rework }}</td><td class="n r">{{ o.scrap }}</td>
          <td><select v-if="o.status === 'waiting' || o.status === 'paused'" :value="o.priority" class="pri" aria-label="优先级" @change="setPri(o, $event)"><option v-for="n in 9" :key="n">{{ n }}</option></select><span v-else class="n">{{ o.priority }}</span></td>
          <td class="n">{{ dateTime(o.started) }}</td><td class="n">{{ dateTime(o.finished) }}</td><td class="dim">{{ o.note || '—' }}</td>
          <td><template v-if="o.status === 'waiting' || o.status === 'paused'"><button class="btn sm" @click="send(`/orders/${o.id}/pause`)">{{ o.status === 'paused' ? '恢复' : '挂起' }}</button> <button class="btn sm danger" @click="send(`/orders/${o.id}/cancel`)">取消</button></template>
            <button v-else-if="o.status === 'active' && !o.closing" class="btn sm" title="停止投料，在制品加工完后结束任务" @click="send(`/orders/${o.id}/cancel`)">提前结单</button></td>
        </tr></tbody></table>
      <div v-if="!orders.length" class="empty">还没有生产任务，请在左侧创建</div>
    </div>
  </div>
</template>

<style scoped>
.wrap { display: grid; grid-template-columns: 270px 1fr; height: 100%; }
form { padding: 8px 14px; border-right: 1px solid var(--line); display: flex; flex-direction: column; gap: 7px; overflow: auto; }
form .sec-h { margin: 0; }
label { display: flex; flex-direction: column; gap: 2px; font-size: 12px; color: var(--dim); min-width: 0; }
label input, label select { width: 100%; color: var(--text); }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.sc { overflow: auto; }
.pg { width: 120px; }
.pri { height: 23px; padding: 0 4px; }
tr.act { background: #1d2f2d; }
@media (max-width: 1020px) { .wrap { grid-template-columns: minmax(0, 1fr); grid-auto-rows: max-content; overflow: auto; } form { border-right: 0; } }
</style>
