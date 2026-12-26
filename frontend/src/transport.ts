/** 与后端的通信方式：默认走 HTTP 与 WebSocket；网页在线版在浏览器内运行同一套后端程序。 */
import * as embed from './embed/client'

export interface Reply { status: number; body: any }
export interface Listener { open(): void; message(m: any): void; close(): void }

export const EMBED = import.meta.env.MODE === 'web'

async function http(method: string, url: string, body?: unknown): Promise<Reply> {
  const r = await fetch('/api' + url, {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  return { status: r.status, body: await r.json().catch(() => ({})) }
}

/** 在线版随页附带的产线配置与设备初始姿态（构建时由后端生成） */
export async function preset(): Promise<{ config: any; frame: any } | null> {
  try { return await (await fetch(new URL('py/preset.json', document.baseURI))).json() } catch { return null }
}

export const request = EMBED ? embed.request : http

/** 建立实时数据通道，断开后自动重连 */
export function connect(on: Listener) {
  if (EMBED) return embed.connect(on)
  let retry = 0
  const start = () => {
    const ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`)
    ws.onopen = () => { retry = 0; on.open() }
    ws.onmessage = (e) => on.message(JSON.parse(e.data))
    ws.onclose = () => {
      on.close()
      setTimeout(start, Math.min(5000, 500 * 2 ** retry++))
    }
  }
  start()
}
