/**
 * 全按钮回归测试：真实点击界面上的每个按钮，并核对后端状态。
 * 会清线、改参数、注入故障，只能对临时数据目录启动的实例运行，不要对正在使用的 8000 端口运行。用法见 CLAUDE.md。
 */
import { open, fly } from './helper.mjs'
const {b,p,errs,api}=await open(1600,950)
let bad=0; const seen=new Set()
await p.evaluate(()=>{ window.__toasts=[]; new MutationObserver(ms=>ms.forEach(m=>m.addedNodes.forEach(n=>n.classList?.contains('toast')&&window.__toasts.push((n.classList.contains('bad')?'✗ ':'✓ ')+n.textContent)))).observe(document.querySelector('.toasts'),{childList:true}) })
const st=()=>p.evaluate(async()=>{ return await new Promise(r=>{const w=new WebSocket('ws://'+location.host+'/ws'); w.onmessage=e=>{const m=JSON.parse(e.data); if(m.t==='status'){w.close(); r(m)}}}) })
const last=async()=>{await p.waitForTimeout(140); return p.evaluate(()=>window.__toasts.splice(0).join(' | '))}
const click=async(sel,expect='✓')=>{ await p.click(sel,{timeout:3000}); const t=await last(); const ok=t.includes(expect); if(!ok) bad++; console.log(ok?'  ok ':'FAIL ',sel.slice(0,70),'→',t) }
const check=(n,c)=>{ if(!c)bad++; console.log(c?'  ok ':'FAIL ',n) }
const dev=n=>p.click(`.row-btn:has-text("${n}")`)
const wait=async(f,ms=15000)=>{const t=Date.now(); while(Date.now()-t<ms){ if(f(await st()))return true; await p.waitForTimeout(150)} return false}
check('停机时提示开始生产', await p.isVisible('.card')); await click('.key.start','✗'); 
// 手动模式：逐台设备点击全部按钮
await click('.seg button:text-is("手动")')
for (const [d,btns] of [['上料机',['补充坯料','单次推料']],['上料输送机',['运行','停止','挡停放行','挡停复位']],['加工输送机',['运行','停止']],['检测输送机',['运行','停止']],['抓取输送机',['运行','停止']],
  ['加工中心',['关门','夹紧','开冷却液','关冷却液','开门','松开','挡停放行','挡停复位','手动换刀']],['视觉检测站',['开光源','关光源','挡停放行','挡停复位','单次测量']],['料箱输送线',['补充空箱','下放空箱','辊道 1 运行','辊道 1 停止','辊道 2 运行','辊道 2 停止','挡停放行','挡停复位']],['出库输送机',['运行','停止']],['返修箱',['清空返修箱']],['报废箱',['清空报废箱']]]) {
  await dev(d); for (const t of btns) { await p.waitForTimeout(t==='停止'||t==='开门'?900:260); await click(`.right .btns .btn:text-is("${t}")`) } }
await dev('六轴机器人'); const q0=(await st()).ai[11]; const jb=p.locator('.jog .btn').nth(1); await jb.scrollIntoViewIfNeeded(); await jb.hover(); await p.mouse.down(); await p.waitForTimeout(900); await p.mouse.up(); await p.waitForTimeout(400); const q1=(await st()).ai[11]; await p.waitForTimeout(700); const q2=(await st()).ai[11]
check(`J1 点动 ${q0/10}→${q1/10}°，松开后停止`, q1-q0>80 && Math.abs(q2-q1)<8)
await wait(s=>!s.manual.task); await click('.right .btns .btn:text-is("回原点")'); check('机器人回原点', await wait(s=>!s.manual.task&&Math.abs(s.ai[11])<3))
await dev('堆垛机'); await p.fill('.goto input >> nth=0','3'); await p.fill('.goto input >> nth=1','2'); await click('.goto .btn'); check('堆垛机到位',await wait(s=>!s.manual.task&&s.ai[17]===10900)); await click('.right .btns .btn:text-is("回原点")'); await wait(s=>!s.manual.task)
await click('.seg button:text-is("自动")'); await click('.key:text-is("复位")'); await wait(s=>s.state==='idle'); await click('.key.start','清线'); await click('.key:text-is("清线")','') ; await click('.key:text-is("确认清线")')
await click('.key:text-is("复位")'); await wait(s=>s.state==='idle'); await click('.key.start'); check('自动运行', (await st()).state==='run')
for (const k of [2,5,10]) await click(`.topbar .seg button:text-is("${k}×")`)
// 任务、参数、I/O
const tab=n=>p.click(`.dock nav button:has-text("${n}")`)
await tab('生产任务'); await p.fill('form input[type=number]','3'); await p.selectOption('form select >> nth=1','1'); await click('form .btn.primary'); await click('tbody .btn:text-is("挂起") >> nth=0'); await p.waitForTimeout(400); await click('tbody .btn:text-is("恢复") >> nth=0'); await p.waitForTimeout(400); await p.selectOption('tbody .pri >> nth=1','2'); console.log('  优先级',await last()); await click('tbody .btn.danger >> nth=1'); await p.waitForTimeout(300); await click('tbody .btn:text-is("提前结单")')
await tab('参数设置'); await p.fill('.p label:has-text("进给倍率") input','120'); await click('.p .btn:text-is("保存参数")'); check('参数已下发', (await st()).ao[2]===120); await p.selectOption('.p label:has-text("刀具磨损补偿") select','0'); await click('.p .btn:text-is("保存参数")'); await p.fill('.p label:has-text("进给倍率") input','999'); await click('.p .btn:text-is("保存参数")','✗'); await p.click('.p .btn:text-is("放弃修改")'); await p.click('.p .btn:text-is("填入默认值")'); await click('.p .btn:text-is("保存参数")')
await tab('I/O'); await p.fill('.io .tb input >> nth=0','低料位'); await p.hover('.io .row >> nth=0'); await click('.io .row >> nth=0 >> button:text-is("置 1")'); await p.waitForTimeout(400); check('强制生效',Object.keys((await st()).force).length===1); await p.click('.io .btn:text-is("取消全部强制")'); await p.waitForTimeout(400); check('取消强制',Object.keys((await st()).force).length===0)
check('有入库', await wait(s=>s.kpi.stored>=1,20000)); await tab('立体仓库'); await p.waitForTimeout(400); await p.click('.cell.full >> nth=0'); await click('.info .btn'); check('出库完成',await wait(s=>s.kpi.shipped>=1,20000))
// 程序监视：当前步与后端一致，联锁条件、定时器、计数器均有数据
await tab('程序监视'); await p.waitForTimeout(400); check('六个工站各有一个当前步', await p.locator('.prog .flow li.on').count()===6); check('启动联锁满足', (await p.textContent('.prog .side h4 >> nth=0')).includes('条件满足')); check('定时器与计数器', await p.locator('.prog .row').count()>=16)
// 故障注入与恢复
await p.click('.tabs button:has-text("故障注入")'); await click('.f:has-text("伺服报警") button'); check('故障停机',await wait(s=>s.state==='fault')); await tab('报警'); await p.waitForTimeout(300); await click('.cur .btn:text-is("全部确认")'); await click('.key:text-is("复位")','✗'); await click('.f:has-text("伺服报警") button'); await p.waitForTimeout(200); await click('.key:text-is("复位")'); await wait(s=>s.state==='idle'); await click('.key.start'); await p.waitForTimeout(300); await click('.key:text-is("停止")'); check('受控停止',await wait(s=>s.state==='stopped')); await click('.key.start')
await click('.estop'); check('急停',(await st()).state==='estop'); await p.waitForTimeout(300); await click('.estop'); await p.waitForTimeout(300); await click('.key:text-is("复位")'); await wait(s=>s.state==='idle'); await click('.key.start')
await click('.sec-h .btn:text-is("统计清零")'); check('统计清零',(await st()).kpi.total<=1)
// 生产报表：四个时段、图表与明细切换，合计与各时段、停机原因与故障时长相符
await tab('生产报表'); for (const r of ['近 8 小时','近 7 天','近 30 天','近 24 小时']) { await p.click(`.dock .seg button:text-is("${r}")`); await p.waitForTimeout(250) }
await p.waitForTimeout(400); check('报表合计显示', +(await p.textContent('.dock dl dd >> nth=0')).replace(/\D/g,'')>0); check('停机原因列出', await p.locator('.dock .why li').count()>=1)
await p.click('.dock .seg button:text-is("明细")'); check('明细表有数据', await p.locator('.dock .sc tbody tr').count()>=1); await p.click('.dock .seg button:text-is("图表")')
const rep=await p.evaluate(async()=>(await fetch('/api/report?by=hour&count=24')).json()); check('报表产量一致', rep.total.total>0&&rep.rows.reduce((a,r)=>a+r.total,0)===rep.total.total); check('停机时长一致', Math.abs(rep.reasons.reduce((a,r)=>a+r.seconds,0)-rep.total.fault)<5)
// 单件追溯：按序列号查询、点击列表、从货位进入，工步时间递增
await tab('质量追溯'); await p.fill('.find input','1'); await p.click('.find .btn'); await p.waitForSelector('.tv li'); check('追溯工步 '+await p.locator('.tv li').count(), await p.locator('.tv li').count()>=7); check('追溯位置 '+await p.textContent('.tv .end'), /仓库|出库|料箱/.test(await p.textContent('.tv .end')))
const tr=await p.evaluate(async()=>(await fetch('/api/parts/1')).json()); check('工步时间递增', tr.steps.every((x,i,a)=>!i||x.t>=a[i-1].t))
await p.click('.tv .btn:text-is("返回列表")'); await p.click('tr.go >> nth=0'); await p.waitForSelector('.tv li'); await p.click('.tv .btn:text-is("返回列表")'); await p.fill('.find input','99999'); await p.click('.find .btn'); await p.waitForTimeout(300); check('不存在的序列号有提示', (await p.textContent('.tv .empty')).includes('没有序列号')); await p.click('.tv .btn:text-is("返回列表")')
await wait(s=>s.kpi.stored>s.kpi.shipped,20000); await tab('立体仓库'); await p.waitForTimeout(400); await p.click('.cell.full >> nth=0'); await p.click('.info .sn >> nth=0'); await p.waitForSelector('.tv li'); check('从货位进入追溯', await p.isVisible('.tv')); await p.click('.tv .btn:text-is("返回列表")')
// 设备保养：缩短周期触发到期提醒，运行中不能登记，停止后登记并清除提醒
await tab('设备保养'); const cam='.tbl tr:has-text("镜头清洁")'; check('运行中不能登记', await p.isDisabled(cam+' .op .btn'))
await p.fill(cam+' .iv input','5'); await p.press(cam+' .iv input','Enter'); check('周期过小被拒绝', (await last()).includes('✗')); await p.fill(cam+' .iv input','10'); await p.press(cam+' .iv input','Enter'); await wait(s=>s.alarms.some(a=>a.code==='W701')); check('到期提醒', (await st()).alarms.some(a=>a.code==='W701'))
await click('.key:text-is("停止")'); await wait(s=>s.state==='stopped'); await p.waitForTimeout(300); await p.click(cam+' .op .btn'); await p.fill(cam+' .op input','回归测试'); await click(cam+' .op .btn.primary'); await p.waitForTimeout(700); check('保养已登记', (await p.textContent('.his')).includes('回归测试')); check('提醒已清除', !(await st()).alarms.some(a=>a.code==='W701'))
await p.fill(cam+' .iv input','10000'); await p.press(cam+' .iv input','Enter'); await last(); await click('.key.start')
// 视图与面板
for (const v of ['俯视','设备跟随','自由视角']) await p.click(`.tools .seg button:text-is("${v}")`); for (const q of ['medium','low','high']) await p.selectOption('.tools.end select',q); await p.click('.tools.end .btn'); check('标签隐藏',await p.evaluate(()=>document.querySelector('.labels-layer').classList.contains('hidden'))); await p.click('.tools.end .btn')
await p.click('.act:text-is("放大")'); await p.click('.act:text-is("还原")'); await p.click('.act:text-is("收起")'); await p.click('.act:text-is("展开")')
// 画布点击拾取
await fly(p); const pt=await p.evaluate(()=>{const s=window.__scene,V=s.camera.position.constructor; const v=new V(-4.4,2.2,.8).project(s.camera); const r=document.querySelector('.labels-layer').getBoundingClientRect(); return [r.left+(v.x+1)/2*r.width, r.top+(1-v.y)/2*r.height]}); await p.mouse.click(...pt); await p.waitForTimeout(400); check('点击三维加工中心 → '+await p.textContent('.title b'), (await p.textContent('.title b'))==='加工中心')
for (const n of ['parts','alarms','history']) check('导出 '+n, await p.evaluate(async n=>(await (await fetch(`/api/export/${n}.csv`)).text()).split('\n').length>1,n))
await tab('生产报表'); const [dl]=await Promise.all([p.waitForEvent('download'), p.click('.dock .btn:text-is("导出 CSV")')]); check('下载报表 '+dl.suggestedFilename(), dl.suggestedFilename()==='smartfactory_report_hour.csv')
// 停机后重新打开页面，用“开始生产”一步启动
await p.click('.key:text-is("停止")'); await wait(s=>s.state==='stopped'); check('停止后不弹出提示', !(await p.isVisible('.card'))); await p.reload(); await p.waitForSelector('.card'); await p.click('.card .btn.primary'); check('一键开始生产', await wait(s=>s.state==='run',30000)); await p.waitForTimeout(500); check('提示已收起', !(await p.isVisible('.card')))
console.log('失败',bad,'控制台',errs.filter(e=>!/409|400/.test(e))); await b.close()
process.exit(bad ? 1 : 0)
