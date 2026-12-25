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
$('#refresh').onclick=refresh
$('form').onsubmit=e=>{
  e.preventDefault()
  submit($('form button'),'',{topic:$('#topic').value})
}
refresh()
