const $ = s => document.querySelector(s)
const stages = {plan:'制定计划',research:'搜集证据',critic:'评审',revise:'补充计划',write:'撰写报告',validate:'校验引用'}
const date = t => t ? new Date(t).toLocaleString('zh-CN',{hour12:false}) : '准备中'
const step = r => r.next?.map(n => stages[n] || n).join('、') || '结束'
const state = r => r.running ? '运行中' : r.error ? '异常' : r.next?.length ? '可继续' : '已完成'
let tasks = [], timer, generation = 0, selected, cursor
function add(root,tag,text){
  const el=document.createElement(tag)
  el.textContent=text
  root.append(el)
  return el
}
function row(root){
  const el=add(root,'div','')
  el.className='row'
  return el
}
async function api(path='',body){
  const res=await fetch('/api/research'+path,body===undefined ? {} : {
    method:'POST',headers:{'Content-Type':'application/json','X-Workspace':'research'},body:JSON.stringify(body)
  })
  const data=await res.json()
  if(!res.ok)throw Error(typeof data.detail==='string'?data.detail:'请求失败，请检查服务')
  return data
}
function showQueries(root,r,history=false){
  const completed=r.completed||[], pending=r.pending||[]
  if(history){
    if(r.status==='researched' && completed.length)add(root,'div','本次查询：'+completed.at(-1))
    if(r.next?.includes('research') && pending.length)add(root,'div','下一条查询：'+pending[0])
    return
  }
  if(pending.length)add(root,'p','待处理查询：'+pending[0]).className='query'
  else if(completed.length)add(root,'p','最近完成的查询：'+completed.at(-1)).className='query'
  const details=add(root,'details','')
  details.open=expanded.has(r.id)
  details.ontoggle=()=>{
    if(!details.isConnected)return
    if(details.open)expanded.add(r.id)
    else expanded.delete(r.id)
  }
  add(details,'summary',completed.length+pending.length?'查询明细与线程 ID':'查看线程 ID')
  for(const query of completed)add(details,'p','已完成 · '+query)
  for(const query of pending)add(details,'p','待处理 · '+query)
  add(details,'p','线程 ID · '+r.id)
}
const expanded=new Set()
function render(){
  const list=$('#list'), filter=$('select').value
  list.replaceChildren()
  const shown=tasks.filter(r=>!filter||filter===state(r))
  $('#count').textContent='研究线程 · '+shown.length
  if(!shown.length)list.textContent=filter?'该状态下暂无任务。':'还没有研究线程，在上方输入问题开始研究。'
  for(const r of shown){
    const card=add(list,'div','')
    card.className='record'
    const top=row(card)
    add(top,'b',r.pausing?'暂停中':state(r)).dataset.state=state(r)
    add(top,'span',date(r.time))
    const test=(r.id.startsWith('process-test-') && r.topic==='process recovery') ||
      (r.id.startsWith('checkpoint-test-') && r.topic==='topic')
    add(card,'p',test?'恢复测试 · 原始问题':'原始研究问题').className='questionLabel'
    add(card,'h3',r.topic)
    showQueries(card,r)
    if(r.error)add(card,'p',r.error).className='error'
    const bottom=row(card), info=add(bottom,'div','')
    if(r.done+r.todo){
      const bar=add(info,'progress','')
      bar.max=r.done+r.todo
      bar.value=r.done
      bar.setAttribute('aria-label','已完成查询')
    }
    add(info,'span',!r.time?'尚无检查点':'完成 '+r.done+' 个查询 · 待处理 '+r.todo+(r.next.length?' · '+(r.running?'当前':'下一步')+' '+step(r):''))
    const actions=row(bottom)
    if(r.time)add(actions,'button',r.next.length?'检查点历史':'报告与历史').onclick=()=>historyFor(r)
    if(r.external)add(actions,'span','其他进程正在运行')
    else if(r.running||r.next?.length){
      const button=add(actions,'button',r.running?'暂停':'继续研究')
      button.className='primary'
      button.disabled=!!r.pausing
      button.onclick=()=>submit(button,'/'+(r.running?'pause':'resume')+'?key='+encodeURIComponent(r.id),{})
    }
  }
}
async function refresh(){
  clearTimeout(timer)
  const seq=++generation
  try{
    const data=await api()
    if(seq!==generation)return
    tasks=data.tasks
    $('#store').textContent=data.persistent?'PostgreSQL · 可跨进程恢复':'内存模式 · 服务重启后进度丢失'
    render()
  }catch(e){
    if(seq===generation)$('#list').textContent=e.message
  }finally{
    if(seq===generation)timer=setTimeout(refresh,tasks.some(r=>r.running)?3000:30000)
  }
}
async function submit(button,path,body){
  button.disabled=true
  $('#error').textContent=''
  try{
    await api(path,body)
    if(!path)$('#topic').value=''
    $('select').value=''
    await refresh()
  }catch(e){$('#error').textContent=e.message}
  finally{button.disabled=false}
}
async function historyFor(r,more=false){
  const timeline=$('#timeline')
  if(!more){
    selected=r
    $('#title').textContent='原始问题：'+r.topic
    $('dialog details').open=false
    $('dialog details').hidden=true
    timeline.textContent='正在读取…'
    $('dialog').showModal()
  }
  $('#more').hidden=true
  try{
    const data=await api('/history?'+new URLSearchParams({key:r.id,...(more?{before:cursor}:{})}))
    if(selected!==r)return
    if(!more)timeline.replaceChildren()
    $('dialog details').hidden=!data.report
    $('pre').textContent=data.report||''
    for(const item of data.items){
      const entry=add(timeline,'p',date(item.time)+' · '+item.topic+' · 已完成 '+item.done+' 个查询 · '+(item.next.length?'下一步 '+step(item):'研究结束'))
      showQueries(entry,item,true)
    }
    cursor=data.before
    $('#more').hidden=!cursor
  }catch(e){timeline.textContent=e.message}
}
$('#more').onclick=()=>historyFor(selected,true)
$('#close').onclick=()=>$('dialog').close()
$('select').onchange=render
$('form').onsubmit=e=>{
  e.preventDefault()
  submit($('form button'),'',{topic:$('#topic').value})
}
// The chat sidebar folds a recovery chain into one turn. Here each attempt stays visible.
const runNames={running:'运行中',cancelled:'已取消',failed:'失败',interrupted:'已中断',done:'已完成'}
const eventNames={memory_recall:'召回已确认记忆',memory_candidate:'生成候选记忆',run_started:'启动任务',run_recovered:'从检查点恢复',before_model:'请求模型前保存检查点',
 model_tools:'模型返回工具请求',tool_call:'调用工具',tool_result:'工具返回',after_tools:'工具回合结束，保存检查点',
 answer:'生成回答',done:'执行完成',failed:'执行失败',cancelled:'执行取消',interrupted:'服务中断'}
let records=[],activeRun,runTimer,runVersion=0
const runDialog=$('#runDialog')
async function runApi(path='',post=false){
 const res=await fetch('/api/runs'+path,post?{method:'POST',headers:{'X-Workspace':'research'}}:{})
 const data=await res.json()
 if(!res.ok)throw Error(data.detail||'无法读取运行记录')
 return data
}
function runBadge(root,r){
 const label=runNames[r.state]||r.state
 const badge=add(root,'b',r.cancel&&r.state==='running'?'取消中':label)
 badge.dataset.state=label
}
function showRuns(){
 const box=$('#runList'),filter=$('#runFilter').value,q=$('#runSearch').value.trim().toLowerCase()
 const session=new URLSearchParams(location.search).get('session')
 $('#allSessions').hidden=!session
 const filtered=session?records.filter(r=>r.session_id===session):records
 const visible=filtered.filter(r=>(!filter||(filter==='resume'?r.resumable:r.state===filter))&&
  (r.question.toLowerCase().includes(q)||r.id.includes(q)))
 $('#runCount').textContent=visible.length+' 次运行 · '+filtered.filter(r=>r.resumable).length+' 个可恢复'
 box.replaceChildren()
 if(!visible.length)box.textContent=records.length?'没有匹配的运行记录。':'暂无会话运行记录。可从工作台发送问题。'
 for(const r of visible){
  const card=add(box,'div','')
  card.className='record'
  const top=row(card)
  runBadge(top,r)
  add(top,'span',(r.engine==='legacy'?'导入于 ':'')+date(r.created_at))
  add(card,'h3',r.question)
  const skillNames={'deep-research':'深度研究','literature-review':'文献综述','paper-reading':'论文精读'}
  add(card,'p',[skillNames[r.skill]||r.skill||'普通对话',r.engine==='legacy'?'历史导入':r.recovered_from_run_id?'恢复运行':'首次运行','Run '+r.id.slice(0,8)].join(' · '))
  if(r.state==='running'&&r.progress)add(card,'p',r.progress)
  if(r.detail)add(card,'p',r.detail)
  const bottom=row(card)
  add(bottom,'span',r.engine==='legacy'?'历史问答 · 无执行轨迹':r.engine==='langgraph'?'深度研究 · 查看研究线程':'第 '+(r.turn||0)+' / '+r.budget+' 步 · '+r.tokens.toLocaleString()+' Tokens · '+(r.saved?'已保存检查点':'暂无检查点'))
  const controls=row(bottom)
  add(controls,'a','进入对话 ↗').href='/#chat/'+r.session_id
  add(controls,'button','运行详情').onclick=()=>openRun(r.id)
  controlsFor(controls,r)
 }
}
function controlsFor(root,r){
 if(r.engine==='langgraph'){
  add(root,'a','研究进度').href='/tasks#research'
  return
 }
 if(r.state==='running'&&!r.cancel)add(root,'button','取消执行').onclick=e=>operate(r,'cancel',e.target)
 if(!r.resumable)return
 if(r.uncertain){
  if(!runDialog.contains(root)){
   add(root,'button','核对后恢复').onclick=()=>openRun(r.id)
   return
  }
  add(root,'span','工具 '+r.uncertain+' 是否已生效未知，请先核对。')
  add(root,'button','跳过并恢复').onclick=e=>operate(r,'resume?decision=skip',e.target)
  add(root,'button','重试该工具').onclick=e=>operate(r,'resume?decision=retry',e.target)
 }else{
  const b=add(root,'button','继续执行')
  b.className='primary'
  b.onclick=()=>operate(r,'resume',b)
 }
}
async function operate(r,action,button){
 if(action.includes('retry')&&!confirm('重试工具可能重复写入或发送数据，确认重试？'))return
 button.disabled=true
 try{
  const data=await runApi('/'+r.id+'/'+action,true)
  if(runDialog.open||action.startsWith('resume'))activeRun=data.id
  if(activeRun&&!runDialog.open)runDialog.showModal()
  await refreshRuns()
 }catch(e){$(runDialog.open?'#runNotice':'#runError').textContent=e.message}
 finally{button.disabled=false}
}
function openRun(id){
 activeRun=id
 if(!runDialog.open)runDialog.showModal()
 runDialog.scrollTop=0
 refreshRuns()
}
function paintRun({run:r,events,checkpoint}){
 const root=$('#runContents')
 root.replaceChildren()
 add(root,'h3',r.question)
 add(root,'p','Run '+r.id)
 add(root,'p','会话 '+r.session_id)
 if(r.stop_reason&&r.state!=='done')add(root,'p','停止原因 · '+(r.stop_reason==='host_restart'?'服务中断':runNames[r.state]))
 add(root,'p',(r.engine==='legacy'?'导入于 '+date(r.created_at):'开始 '+date(r.started_at))+' · '+runNames[r.state]+' · 累计 '+r.tokens+' Tokens')
 if(r.completed_at&&r.engine!=='legacy')add(root,'p','结束 '+date(r.completed_at))
 if(r.detail)add(root,'p',r.detail)
 const links=row(root)
 add(links,'a','进入对话 ↗').href='/#chat/'+r.session_id
 for(const [label,id] of [['恢复来源',r.recovered_from_run_id],['后续运行',r.child_id]]){
  if(id)add(links,'button',label+' · '+id.slice(0,8)).onclick=()=>openRun(id)
 }
 controlsFor(links,r)
 add(root,'h3','最近检查点')
 add(root,'p',checkpoint?date(checkpoint.updated_at)+' · '+(eventNames[checkpoint.phase]||'旧版快照')+' · 第 '+checkpoint.sequence+' 步':'尚未保存')
 add(root,'h3','执行时间线')
 for(const e of events){
  const text=[new Date(e.event_time).toLocaleTimeString('zh-CN'),e.step?'第 '+e.step+' 步':'',eventNames[e.type]||e.type,e.tool,e.memory_ids?.length?e.memory_ids.length+" 条":"",
   e.tokens?e.tokens+' Tokens':'',e.decision==='skip'?'跳过工具':e.decision==='retry'?'确认重试':'',e.inherited?'沿用上次结果':''].filter(Boolean)
  add(root,'p',text.join(' · ')).className='eventLine'
 }
 if(!events.length)add(root,'p','此记录没有可查看的执行事件。')
 if(r.result?.answer){add(root,'h3','最终回答');add(root,'pre',r.result.answer)}
}
async function refreshRuns(){
 clearTimeout(runTimer)
 const v=++runVersion
 try{
  const rows=await runApi()
  if(v!==runVersion)return
  records=rows
  $('#runError').textContent=''
  showRuns()
  if(activeRun&&runDialog.open){
   const data=await runApi('/'+activeRun+'/events')
   if(v===runVersion&&runDialog.open)paintRun(data)
  }
 }catch(e){$(runDialog.open?'#runNotice':'#runError').textContent=e.message}
 finally{
  if(v===runVersion&&!$('#runsPane').hidden)runTimer=setTimeout(refreshRuns,records.some(r=>r.state==='running')?2500:12000)
 }
}
$('#runClose').onclick=()=>runDialog.close()
runDialog.onclose=()=>{activeRun=null;$('#runNotice').textContent='';if(location.hash.startsWith('#runs/'))history.replaceState(null,'','#runs')}
$('#runFilter').onchange=showRuns
$('#runSearch').oninput=showRuns
function choosePane(){
 const runs=location.hash!=='#research'
 $('#runsPane').hidden=!runs
 $('#researchPane').hidden=runs
 $('#store').hidden=runs
 $('#runsTab').setAttribute('aria-pressed',String(runs))
 $('#researchTab').setAttribute('aria-pressed',String(!runs))
 clearTimeout(timer);clearTimeout(runTimer)
 generation++;runVersion++
 if(runs){
  const id=location.hash.split('/')[1]
  if(id&&/^[0-9a-f-]{36}$/i.test(id))openRun(id)
  else refreshRuns()
 }
 else refresh()
}
$('#allSessions').onclick=()=>location.assign('/tasks')
$('#runsTab').onclick=()=>location.hash='runs'
$('#researchTab').onclick=()=>location.hash='research'
$('#refresh').onclick=()=>$('#runsPane').hidden?refresh():refreshRuns()
window.addEventListener('hashchange',choosePane)
choosePane()
