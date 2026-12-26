import { BarChart, LineChart, ScatterChart } from 'echarts/charts'
import { GridComponent, MarkLineComponent, TooltipComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { onActivated, onBeforeUnmount, onMounted, type Ref } from 'vue'

echarts.use([BarChart, LineChart, ScatterChart, GridComponent, TooltipComponent, MarkLineComponent, CanvasRenderer])
export { echarts }

export const INK = { text: '#9aa5aa', faint: '#758087', grid: '#2c3236', axis: '#454e54', accent: '#34b3a6', warn: '#dba63f', fault: '#e0604f' }
export const tooltip = { trigger: 'axis' as const, backgroundColor: '#2a2f33', borderColor: '#4a545a', borderWidth: 1, padding: [6, 10] as [number, number], textStyle: { color: '#dde3e5', fontSize: 12 }, axisPointer: { lineStyle: { color: '#7b868c' } } }

/** 创建随容器自适应的图表实例 */
export function useChart(el: Ref<HTMLElement | undefined>, group?: string) {
  let c: echarts.ECharts | null = null
  let ro: ResizeObserver | null = null
  onMounted(() => {
    c = echarts.init(el.value!)
    if (group) { c.group = group; echarts.connect(group) }
    ro = new ResizeObserver(() => { if (el.value?.clientWidth) c?.resize() })
    ro.observe(el.value!)
  })
  onActivated(() => c?.resize())
  onBeforeUnmount(() => { ro?.disconnect(); c?.dispose() })
  return () => c
}
