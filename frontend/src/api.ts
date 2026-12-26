import { reactive } from 'vue'
import { request } from './transport'

export interface Toast { id: number; ok: boolean; text: string }
export const toasts = reactive<Toast[]>([])
let seq = 0

export function toast(text: string, ok = true) {
  const id = ++seq
  toasts.push({ id, ok, text })
  if (toasts.length > 4) toasts.shift()
  setTimeout(() => {
    const i = toasts.findIndex((t) => t.id === id)
    if (i >= 0) toasts.splice(i, 1)
  }, ok ? 2600 : 5000)
}

export async function get<T>(url: string): Promise<T> {
  const r = await request('GET', url)
  if (r.status !== 200) throw new Error(typeof r.body.detail === 'string' ? r.body.detail : `请求失败（${r.status}）`)
  return r.body
}

/** 发送操作指令；失败时显示后端返回的联锁或校验原因 */
export async function send(url: string, body?: unknown, opt: { quiet?: boolean; method?: string } = {}): Promise<boolean> {
  try {
    const { status, body: j } = await request(opt.method ?? 'POST', url, body)
    if (status !== 200) {
      toast(typeof j.detail === 'string' ? j.detail : '输入内容不正确，请检查后重试', false)
      return false
    }
    if (!opt.quiet) toast(j.message ?? '操作成功')
    return true
  } catch {
    toast('无法连接后端服务', false)
    return false
  }
}
