<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { send } from '../api'
import { analog, bit, config, devState, deviceName, maint, num, openDock, selected, status, tagsBy, warehouse } from '../store'

type Row = [label: string, value: string | number, unit?: string, warn?: boolean]
const s = computed(() => status.value!)
const id = computed(() => selected.value)
const yes = (b: boolean, a = '是', c = '否') => (b ? a : c)
const L = computed(() => config.value!.layout)

const rows = computed<Row[]>(() => {
  const t = s.value.twin, d = id.value
  if (!d) return []
  if (d.startsWith('cv')) {
    const n = d.toUpperCase() as 'CV1', r = L.value.CONVEYORS[n]
    return [['实际速度', num(t.speeds[n], 2), 'm/s'], ['速度给定', num(analog('AO', 'CV_SPEED'), 2), 'm/s'], ['电机电流', num(analog('AI', `${n}_AMP`), 2), 'A'],
      ['热继电器', yes(bit('DI', `${n}_OL_OK`), '正常', '过载跳闸'), '', !bit('DI', `${n}_OL_OK`)], ['输送段长度', num(r[1] - r[0], 2), 'm'], ['累计运行', num(t.hours[n], 2), 'h']]
  }
  switch (d) {
    case 'feeder': return [['料仓余量', `${analog('AI', 'MAG_COUNT')} / ${L.value.MAGAZINE_MAX}`, '件', bit('DI', 'MAG_LOW')], ['推料气缸', bit('DI', 'FEED_EXT') ? '伸出到位' : bit('DI', 'FEED_RET') ? '缩回到位' : '动作中'], ['上料位光电', yes(bit('DI', 'S1_FEED'), '有工件', '无工件')]]
    case 'cnc': return [['主轴转速', analog('AI', 'CNC_RPM'), 'rpm'], ['主轴负载', num(analog('AI', 'CNC_LOAD')), '%'], ['主轴温度', num(analog('AI', 'CNC_TEMP')), '℃', s.value.alarms.some((a) => a.code === 'W201' || a.code === 'E204')],
      ['加工进度', num(t.progress * 100, 0), '%'], ['进给倍率', analog('AO', 'CNC_FEED'), '%'], ['刀具计数', t.tool, '件', s.value.alarms.some((a) => a.code === 'W202')], ['刀具磨损（仿真真值）', num(t.wear * 100), '%'],
      ['上一循环', num(t.cnc_cycle), 's'], ['加工门', bit('DI', 'CNC_CLOSED') ? '关闭' : bit('DI', 'CNC_OPEN') ? '打开' : '动作中'], ['夹具', bit('DI', 'CNC_CLAMPED') ? '夹紧' : bit('DI', 'CNC_UNCLAMPED') ? '松开' : '动作中']]
    case 'vision': { const v = analog('AI', 'CAM_DEV'); return [['最近测量偏差', v >= 900 ? '未加工件' : (v > 0 ? '+' : '') + num(v), v >= 900 ? '' : 'µm'], ['相机', yes(bit('DI', 'CAM_READY'), '就绪', '通讯中断'), '', !bit('DI', 'CAM_READY')], ['光源', yes(bit('DO', 'CAM_LIGHT'), '点亮', '关闭')], ['近 50 件合格率', s.value.kpi.yield_recent == null ? '—' : num(s.value.kpi.yield_recent * 100), '%']] }
    case 'robot': return [...[1, 2, 3, 4, 5, 6].map((n) => [`J${n} 角度`, num(analog('AI', `ROB_J${n}`)), '°'] as Row), ['夹爪中心 X', num(t.tcp[0], 3), 'm'], ['夹爪中心 Y', num(t.tcp[1], 3), 'm'], ['夹爪中心 Z', num(t.tcp[2], 3), 'm'],
      ['最大关节速度', num(t.rob_speed), '°/s'], ['速度倍率', analog('AO', 'ROB_SPEED'), '%'], ['夹爪', yes(bit('DI', 'ROB_GRIPPED'), '有工件', '无工件')], ['伺服', yes(bit('DI', 'ROB_READY'), '就绪', '未就绪'), '', !bit('DI', 'ROB_READY')]]
    case 'tote': return [['空箱库存', `${analog('AI', 'TOTE_COUNT')} / ${L.value.TOTE_STACK_MAX}`, '个', !bit('DI', 'TOTE_STOCK')], ['当前箱已装', t.tote, '件'], ['装箱位', yes(bit('DI', 'S7_TOTE_LOAD'), '有箱', '无箱')], ['入库位', yes(bit('DI', 'S8_TOTE_IN'), '有箱', '无箱')]]
    case 'crane': return [['行走位置', num(analog('AI', 'CRANE_X'), 3), 'm'], ['升降位置', num(analog('AI', 'CRANE_Y'), 3), 'm'], ['货叉位置', num(analog('AI', 'CRANE_F'), 3), 'm'], ['行走速度', num(t.crane_v, 2), 'm/s'], ['载货台', yes(bit('DI', 'CRANE_LOADED'), '有箱', '空')],
      ['目标货位', bit('DI', 'CRANE_BUSY') ? `${analog('AO', 'CRANE_COL')} 列 ${analog('AO', 'CRANE_LEVEL')} 层` : '—'], ['变频器', yes(bit('DI', 'CRANE_READY'), '就绪', '故障'), '', !bit('DI', 'CRANE_READY')]]
    case 'rack': { const r = warehouse.value.rack, cap = L.value.RACK_COLS * L.value.RACK_LEVELS; return [['已用货位', `${r.length} / ${cap}`], ['占用率', num((r.length / cap) * 100), '%'], ['库存工件', r.reduce((a, x) => a + x.qty, 0), '件'], ['累计入库', s.value.kpi.stored, '件'], ['累计出库', s.value.kpi.shipped, '件']] }
    case 'outbound': return [['出库口', yes(bit('DI', 'S9_OUT'), '有箱', '空闲')], ['输送机', yes(bit('DO', 'OC'), '运行', '停止')], ['累计出库', s.value.kpi.shipped, '件'], ['排队出库', warehouse.value.requests.length, '箱']]
    case 'rework': return [['箱内数量', `${t.boxes[0]} / ${L.value.NG_CAPACITY}`, '件', bit('DI', 'BOX_RW_FULL')], ['累计返修', s.value.kpi.rework, '件'], ['判定条件', '尺寸大于上偏差']]
    case 'scrap': return [['箱内数量', `${t.boxes[1]} / ${L.value.NG_CAPACITY}`, '件', bit('DI', 'BOX_SC_FULL')], ['累计报废', s.value.kpi.scrap, '件'], ['判定条件', '尺寸小于下偏差']]
    case 'plc': return [['扫描周期', s.value.sys.scan_ms, 'ms'], ['平均执行时间', s.value.sys.scan_us, 'µs'], ['近 10 秒最大', s.value.sys.scan_us_max, 'µs'], ['扫描次数', s.value.sys.scans.toLocaleString()], ['气源压力', analog('AI', 'AIR_KPA'), 'kPa', !bit('DI', 'AIR_OK')],
      ['空压机', yes(t.compressor, '加载', '卸载')], ['产线总功率', num(analog('AI', 'POWER_KW'), 2), 'kW'], ['急停回路', yes(bit('DI', 'ESTOP_OK'), '正常', '断开'), '', !bit('DI', 'ESTOP_OK')], ['驱动主电源', yes(bit('DO', 'DRIVE_PWR'), '接通', '断开')], ['I/O 驱动', s.value.sys.driver.title]]
  }
  return []
})

// ---- 手动控制 ----
const SW: Record<string, [string, string, string][]> = {
  cv1: [['CV1', '运行', '停止'], ['ST1', '挡停放行', '挡停复位']], cv2: [['CV2', '运行', '停止']], cv3: [['CV3', '运行', '停止']], cv4: [['CV4', '运行', '停止']],
  feeder: [['FEED_PUSH', '单次推料', '推料中']], outbound: [['OC', '运行', '停止']],
  cnc: [['CNC_DOOR', '关门', '开门'], ['CNC_CLAMP', '夹紧', '松开'], ['ST2', '挡停放行', '挡停复位'], ['CNC_COOLANT', '开冷却液', '关冷却液']],
  vision: [['CAM_LIGHT', '开光源', '关光源'], ['ST3', '挡停放行', '挡停复位']],
  tote: [['TOTE_DISP', '下放空箱', '下放中'], ['TC1', '辊道 1 运行', '辊道 1 停止'], ['TC2', '辊道 2 运行', '辊道 2 停止'], ['ST4', '挡停放行', '挡停复位']],
}
const TASK: Record<string, [string, string][]> = { cnc: [['tool_change', '手动换刀']], vision: [['cam_trigger', '单次测量']], robot: [['robot_home', '回原点']], crane: [['crane_home', '回原点']] }
const SITE: Record<string, [string, string][]> = { feeder: [['refill_blanks', '补充坯料']], tote: [['refill_totes', '补充空箱']], rework: [['empty_rework', '清空返修箱']], scrap: [['empty_scrap', '清空报废箱']] }
const switches = computed(() => SW[id.value ?? ''] ?? [])
const tasks = computed(() => TASK[id.value ?? ''] ?? [])
const site = computed(() => SITE[id.value ?? ''] ?? [])
const manual = computed(() => s.value.mode === 'manual')
const isOn = (n: string) => !!s.value.manual.switches[n]
const hasManual = computed(() => switches.value.length || tasks.value.length || id.value === 'robot' || id.value === 'crane')
const col = ref(1), lvl = ref(1)

// 点动：按住期间持续发送保持信号，松开立即停止
let jogTimer = 0
const jogging = ref(0)
function jogStart(axis: number) {
  jogStop()
  jogging.value = axis
  const tick = async () => { if (jogging.value === axis && !(await send('/manual/jog', { axis }, { quiet: true }))) jogStop() }
  tick()
  jogTimer = window.setInterval(tick, 200)
}
function jogStop() {
  clearInterval(jogTimer)
  if (jogging.value) send('/manual/jog', { axis: 0 }, { quiet: true })
  jogging.value = 0
}
onBeforeUnmount(jogStop)

const io = computed(() => id.value ? [...tagsBy.value.DI, ...tagsBy.value.DO].filter((t) => t.device === id.value) : [])
const alarms = computed(() => s.value.alarms.filter((a) => a.device === id.value))
const openIo = () => openDock('io')
const care = computed(() => maint.value.filter((x) => x.device === id.value))
</script>

<template>
  <section v-if="!id" class="none">
    <p>点击三维场景或左侧列表中的设备，查看实时参数并进行单机操作。</p>
  </section>
  <template v-else>
    <section class="sec">
      <div class="title"><i class="dot" :data-s="devState(id)[0]" /><b>{{ deviceName(id) }}</b><span class="dim">{{ devState(id)[1] }}</span>
        <button class="btn sm" @click="selected = null">关闭</button></div>
      <div v-for="a in alarms" :key="a.code" class="al" :class="a.level"><b>{{ a.code }} {{ a.text }}</b><span>{{ a.hint }}</span></div>
      <dl><template v-for="[k, v, u, w] in rows" :key="k"><dt>{{ k }}</dt><dd class="n" :class="{ warn: w }">{{ v }}<small v-if="u">{{ u }}</small></dd></template></dl>
      <div v-if="site.length" class="btns"><button v-for="[n, t] in site" :key="n" class="btn" @click="send('/site/' + n)">{{ t }}</button></div>
    </section>
    <section v-if="hasManual" class="sec">
      <div class="sec-h"><span>手动控制</span><span>{{ manual ? s.manual.task ?? '可操作' : '切换到手动模式后可用' }}</span></div>
      <div class="btns">
        <button v-for="[n, a, b] in switches" :key="n" class="btn" :class="{ on: isOn(n) }" :disabled="!manual" @click="send('/manual/switch', { name: n, on: !isOn(n) })">{{ isOn(n) ? b : a }}</button>
        <button v-for="[n, t] in tasks" :key="n" class="btn" :disabled="!manual || !!s.manual.task" @click="send('/manual/task', { name: n })">{{ t }}</button>
      </div>
      <div v-if="id === 'robot'" class="jog">
        <template v-for="n in 6" :key="n">
          <span>J{{ n }}</span>
          <button v-for="d in [-1, 1]" :key="d" class="btn sm n" :class="{ on: jogging === n * d }" :disabled="!manual" @pointerdown="jogStart(n * d)" @pointerup="jogStop" @pointerleave="jogging && jogStop()" @pointercancel="jogStop" @contextmenu.prevent
            @keydown.space.prevent="jogging || jogStart(n * d)" @keyup.space="jogStop">{{ d < 0 ? '−' : '+' }}</button>
        </template>
        <p class="faint">按住点动，松开停止</p>
      </div>
      <div v-if="id === 'crane'" class="goto">
        <label>列 <input v-model.number="col" type="number" min="1" :max="L.RACK_COLS" /></label><label>层 <input v-model.number="lvl" type="number" min="1" :max="L.RACK_LEVELS" /></label>
        <button class="btn" :disabled="!manual || !!s.manual.task" @click="send('/manual/task', { name: 'crane_goto', col, level: lvl })">移动到货位</button>
      </div>
    </section>
    <section v-if="care.length" class="sec">
      <div class="sec-h"><span>保养</span><button class="btn sm" @click="openDock('maint')">打开保养计划</button></div>
      <div v-for="m in care" :key="m.id" class="care"><span>{{ m.text }}</span><em class="n" :class="{ warn: m.state !== 'ok' }">{{ m.used.toLocaleString() }} / {{ m.interval.toLocaleString() }} {{ m.unit }}</em><div class="bar"><i :class="m.state" :style="{ width: Math.min(100, m.ratio * 100) + '%' }" /></div></div>
    </section>
    <section v-if="io.length" class="sec last">
      <div class="sec-h"><span>关联 I/O</span><button class="btn sm" @click="openIo">打开 I/O 表</button></div>
      <div v-for="t in io" :key="t.addr" class="io"><i class="dot" :data-s="bit(t.kind as 'DI', t.name) ? 'run' : ''" /><span class="n faint">{{ t.addr }}</span><span>{{ t.desc }}</span></div>
    </section>
  </template>
</template>

<style scoped>
.none { padding: 26px 22px; color: var(--dim); }
.none p { margin: 0; }
.title { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
.title b { font-size: 15px; white-space: nowrap; }
.title .dim { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.title .btn { margin-left: auto; }
.al { padding: 6px 10px; border-left: 2px solid var(--warn); background: #332c1c; margin-bottom: 6px; font-size: 12px; }
.al.fault { border-left-color: var(--fault); background: #3a2520; color: inherit; }
.al.warn { color: inherit; }
.al b { display: block; font-weight: 500; }
.al span { color: #b9b4a8; }
dl { display: grid; grid-template-columns: 1fr auto; margin: 0; }
dt, dd { margin: 0; padding: 3px 0; border-bottom: 1px solid #2a3034; }
dt { color: var(--dim); }
dd { text-align: right; font-size: 14px; }
dd small { color: var(--faint); margin-left: 4px; font-size: 12px; }
.btns { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin-top: 8px; }
.jog { display: grid; grid-template-columns: 22px 1fr 1fr 22px 1fr 1fr; gap: 5px 6px; align-items: center; margin-top: 8px; }
.jog span { color: var(--dim); text-align: right; }
.jog .btn { touch-action: none; font-size: 15px; }
.jog p { grid-column: 1 / -1; margin: 2px 0 0; font-size: 12px; }
.goto { display: flex; gap: 8px; margin-top: 8px; align-items: center; }
.goto input { width: 48px; }
.goto .btn { flex: 1; }
.care { display: grid; grid-template-columns: 1fr auto; gap: 2px 8px; font-size: 12px; padding: 3px 0; }
.care span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.care em { font-style: normal; color: var(--dim); }
.care em.warn { color: var(--warn); }
.care .bar { grid-column: 1 / -1; height: 4px; }
.care .bar i.soon, .care .bar i.due { background: var(--warn); }
.io { display: grid; grid-template-columns: 10px 48px 1fr; gap: 8px; align-items: center; font-size: 12px; line-height: 1.8; }
.last { border-bottom: 0; }
</style>
