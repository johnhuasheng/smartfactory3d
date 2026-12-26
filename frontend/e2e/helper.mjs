/**
 * 浏览器回归测试的公共部分：打开页面、调用接口、逐帧渲染。
 *   SF_URL       被测地址，默认 http://127.0.0.1:8100/
 *   SF_BROWSER   使用已安装的浏览器：msedge 或 chrome；留空则使用 Playwright 自带的 Chromium
 */
import { chromium } from 'playwright'

const URL = process.env.SF_URL || 'http://127.0.0.1:8100/'

export async function open(w = 1600, h = 950) {
  const b = await chromium.launch({
    channel: process.env.SF_BROWSER || undefined,
    args: process.env.SF_BROWSER ? [] : ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
  })
  const p = await b.newPage({ viewport: { width: w, height: h } })
  const errs=[]
  p.on('console', m => { if (['error','warning'].includes(m.type()) && !/GPU stall|swiftshader/i.test(m.text())) errs.push(m.text().slice(0,300)) })
  p.on('pageerror', e => errs.push('PAGE '+e.message))
  await p.addInitScript(() => { localStorage.setItem('sf-quality-lock','1'); localStorage.setItem('sf-quality', 'high')
    // 软件渲染很慢：停掉连续渲染，只渲染需要查看的帧
    const raf = window.requestAnimationFrame.bind(window); let hold=[]; window.__raf=raf
    window.requestAnimationFrame = f => { if (f.length===1 && window.__scene && String(f).includes('render')) { hold=[f]; window.__step=()=>{const h=hold; hold=[]; h.forEach(x=>x(performance.now()))}; return 0 } return raf(f) } })
  await p.goto(URL, {waitUntil:'commit'})
  await p.waitForFunction(()=>window.__scene, null, {timeout:60000})
  await p.waitForSelector('.key.start', { timeout: 60000 })
  await p.waitForTimeout(500)
  const api=(u,body)=>p.evaluate(async([u,body])=>{const r=await fetch('/api'+u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body??{})});return r.status+' '+JSON.stringify(await r.json())},[u,body])
  const step=(n=2)=>p.evaluate(n=>{ for(let i=0;i<n;i++) window.__step?.() },n)
  const shot = async (path) => { await step(3); await p.screenshot({ path }) }
  return {b,p,errs,api,step,shot}
}
export const fly=(p)=>p.evaluate(()=>{const s=window.__scene; if(s.anim){s.anim.t=0.999} for(let i=0;i<8;i++)window.__step()})
