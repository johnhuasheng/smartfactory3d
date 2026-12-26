<script setup lang="ts">
import { ref } from 'vue'
import { toast } from '../api'
import { EMBED, request } from '../transport'

const props = defineProps<{ url: string }>()
const busy = ref(false)
type Downloads = { save(f: { filename: string; data: string }): Promise<unknown> }

/** 在线版没有下载地址：由页面取得内容后交给宿主保存，不可用时复制到剪贴板 */
async function save() {
  busy.value = true
  try {
    const { status, body } = await request('GET', props.url)
    if (status !== 200) return toast('导出失败', false)
    const host = (window as unknown as { claude?: { use(n: string): Promise<Downloads | null> } }).claude
    const dl = host && (await Promise.race([host.use('downloads'), new Promise<null>((r) => setTimeout(r, 3000, null))]).catch(() => null))
    if (dl) {
      await dl.save({ filename: body.filename, data: body.text })
      return toast(`已导出 ${body.filename}`)
    }
    await navigator.clipboard.writeText(body.text)
    toast('当前环境不能保存文件，表格内容已复制，可粘贴到 Excel')
  } catch {
    toast('没有导出：保存已取消，或当前环境不允许', false)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <button v-if="EMBED" class="btn sm" :disabled="busy" @click="save">导出 CSV</button>
  <a v-else class="btn sm" :href="'/api' + url" download>导出 CSV</a>
</template>
