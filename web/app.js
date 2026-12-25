const $=s=>document.querySelector(s), box=$('textarea'), skill=$('select'), modal=$('body > dialog')
const icons={plus:'M12 5v14M5 12h14',grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',plug:'M7 6v6a5 5 0 0010 0V6M5 6h14M10 2v4M14 2v4M12 17v5',gear:'M3 6h8m4 0h6M3 17h3m4 0h11M15 6a2 2 0 11-4 0 2 2 0 014 0M10 17a2 2 0 11-4 0 2 2 0 014 0',panel:'M3 4h18v16H3zM9 4v16',spark:'M10 4Q10 12 2 13Q10 14 10 22Q11 14 19 13Q11 12 10 4M18 2v6m-3-3h6',up:'M12 20V4M5 11l7-7 7 7',papers:'M7 3h14v14H7zM3 7v14h14M11 8h6m-6 4h4',book:'M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5Q16 3 12 6v14',search:'M17 10a7 7 0 11-14 0 7 7 0 0114 0M15 15l6 6'}
const icon=k=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linejoin="round" stroke-linecap="round"><path d="'+icons[k]+'"/></svg>'
document.querySelectorAll('i[data-i]').forEach(i=>i.innerHTML=icon(i.dataset.i))
const node=(p,t,v)=>{let e=document.createElement(t);e.textContent=v??'';p.append(e);return e}
// Draw two bundles of fine threads, leaving the wordmark clear.
const cloth = $('.hero canvas')
function weave(){
 const w=cloth.clientWidth, h=cloth.clientHeight
 if(!w||!h)return
 const scale=Math.min(devicePixelRatio,3)
 cloth.width=w*scale;cloth.height=h*scale
 const c=cloth.getContext('2d')
 c.scale(scale,scale)
 const width=w<520?w*.27:Math.max(w*.16,(w-345)/2)
 for(const side of [0,1]){
  c.save()
  if(side){c.translate(w,0);c.scale(-1,1)}
  const gradient=c.createLinearGradient(0,0,width,0)
  gradient.addColorStop(0,side?'#fa83b2':'#409dff')
  gradient.addColorStop(.44,side?'#ac63fa':'#625cf5')
  gradient.addColorStop(.72,'#9162ff82')
  gradient.addColorStop(1,'#8d6bff00')
  c.strokeStyle=gradient
  for(let i=0;i<68;i++){
   const t=i/67
   c.beginPath()
   c.lineWidth=.68
   c.globalAlpha=.42+.35*Math.sin(t*Math.PI)
   for(let x=0;x<=width;x+=1.5){
    const u=x/width
    const phase=6.2*u+t*2.5+side*2.6
    const y=h*(.47+.21*Math.cos(phase)+.1*Math.sin(phase*1.8-t*2.4)+.18*(t-.5))
    c.lineTo(x,y)
   }
   c.stroke()
  }
  c.restore()
 }
}
new ResizeObserver(weave).observe(cloth)
let info={}, chats=JSON.parse(localStorage.getItem('zhiyan.v1')||'[]'), current, waiting=false
const labels={'deep-research':'深度研究','paper-reading':'论文精读','literature-review':'文献综述'}
function save(){try{localStorage.setItem('zhiyan.v1',JSON.stringify(chats));return true}catch{$('#alert').textContent='本地空间不足，新对话暂未保存。'}}
const isGraph=id=>info.executors?.[id]==='langgraph'
const skillLabel=id=>(labels[id]||id)
function updateBudget(){
 const deep=isGraph(skill.value), budget=$('#stepBudget')
 budget.title=deep?'限制研究图的查询次数，每次查询可能调用模型多次。':'限制主 Agent 的模型调用次数。'
 budget.setAttribute('aria-label',deep?'研究查询上限':'执行步数上限')
 for(const option of budget.options)option.textContent='最多 '+option.value+(deep?' 次查询':' 步')
}
skill.onchange=updateBudget
function pick(id,text=''){
 skill.value=id;updateBudget();box.value=text;box.focus()
}
function show(title,text){
 $('body > dialog .heading strong').textContent=title;$('#details').textContent=text;modal.showModal()
}
$('body > dialog .heading button').onclick=()=>modal.close()

$('#skills').onclick=()=>{
 show('科研技能','选择流程后，在输入框中补充研究问题。')
 for(let [id,desc] of Object.entries(info.skills||{})){
  node($('#details'),'button',skillLabel(id)+'\n'+desc).onclick=()=>{modal.close();document.body.classList.remove('toggle');pick(id)}
 }
}
$('#mcp').onclick=()=>show('MCP 服务',info.error||(info.servers?.length?'已配置的服务（调用时连接）\n'+info.servers.join('\n'):'尚未配置服务。要使用示例文库，请在项目 .env 中加入以下内容并重启服务。\n\nMY_AGENT_MCP_CONFIG=mcp/mcp.example.json'))
const showMcp = $('#mcp').onclick
$('#mcp').onclick=async()=>{
 showMcp()
 if(!info.servers?.includes('zotero')) return
 const line=node($('#details'),'p','正在检查 Zotero 本地接口…')
 const action=node($('#details'),'button','检索 Zotero 个人文库')
 action.disabled=true
 action.onclick=()=>{modal.close();document.body.classList.remove('toggle');$('#backChat').click();pick('','请通过 research_mcp 的 zotero 服务检索我的文库，列出来源、年份和 DOI。检索词：')}
 try{
   const status=await (await fetch('/api/zotero/status')).json()
   line.textContent=status.message
   action.disabled=!status.message.includes('接口可用')
 }catch{line.textContent='连接失败，请检查 Zotero 和工作台服务。'}
}
$('#settings').onclick=$('#model').onclick=()=>{
 show('工作台设置','模型　'+(info.model||'未知')+'\n密钥　'+(info.ready?'已配置':'未配置')+'\n在 .env 修改 LLM_MODEL、LLM_API_KEY 和 LLM_BASE_URL 后重启。\n\n对话默认保存在此浏览器。手动归档的副本保存在项目库，清除历史不会删除归档。后台任务结果在本机服务内存中暂存最多 24 小时。追问会附带最近 4 轮，最多 12000 字符。')
 node($('#details'),'button','清除所有本地对话').onclick=()=>{if(!waiting&&confirm('确认清除全部对话？')){chats=[];save();modal.close();openChat()}}
}
function render(){
 let list=$('#history');list.replaceChildren()
 if(!chats.length)node(list,'p','暂无历史对话')
 for(let c of chats){
  let b=node(list,'button');node(b,'span',(c.turns.some(t=>t.job)?'研究中 · ':'')+c.title);b.classList.toggle('active',c===current);b.onclick=()=>openChat(c)
 }
 $('#title').textContent=current?.title||'科研工作台'
 $('#home').hidden=!!current
 let area=$('#thread');area.hidden=!current;area.replaceChildren()
 for(let t of current?.turns||[]){
  let a=node(area,'article');node(a,'div',t.question);node(a,'b','Loomind')
  if(!t.answer){
    node(a,'p',t.error==='Failed to fetch'?'旧请求连接中断，未收到研究结果。':t.error||t.progress||(isGraph(t.skill)?'正在启动深度研究，可在「研究任务」中查看进度。':'正在准备回答…'))
    if(t.error)node(a,'button','重新填入问题').onclick=()=>pick(current.skill||'',t.question)
    continue
  }
  let body=node(a,'div');body.innerHTML=t.rendered
  body.querySelectorAll('a').forEach(l=>{l.target='_blank';l.rel='noopener noreferrer'})
  let d=node(a,'details');const stats=t.depth==null?t.tools.length+' 次工具调用':t.depth+' 次研究查询 · '+t.verified+'/'+t.citations+' 条引用找到来源'
  node(d,'summary',stats+' · '+t.sources.length+' 条来源 · '+t.tokens+' tokens')
  if(t.tools.length)node(d,'p',t.tools.join(' → '))
  for(let url of t.sources){
   let p=node(d,'p');if(/^https?:\/\//i.test(url)){let link=node(p,'a',url);link.href=url;link.target='_blank';link.rel='noreferrer'}else p.textContent=url
  }
  let archive=node(a,'button','归档到项目')
  archive.onclick=async()=>{
    const turns=current.turns.slice(0,current.turns.indexOf(t)+1).filter(x=>x.answer).map(({question,answer})=>({question,answer}))
    show('归档到项目','将截至这条回复的 '+turns.length+' 轮问答保存到本机项目库。')
    const target=$('#details')
    const projects=await (await fetch('/api/projects')).json()
    for(const p of projects){
      node(target,'button',p.name).onclick=async()=>{
        const res=await fetch('/api/projects/'+p.id+'/conversations',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace':'research'},body:JSON.stringify({turns})})
        target.textContent=res.ok?'已归档。':'未能归档，请检查内容长度与项目状态。'
        if(res.ok)node(target,'a','打开项目').href='/projects?id='+p.id
      }
    }
    if(!projects.length)node(target,'a','先创建科研项目').href='/projects'
  }
  let copy=node(a,'button','复制回答');copy.onclick=async()=>{await navigator.clipboard.writeText(t.answer);copy.textContent='已复制'}
 }
 area.scrollTop=area.scrollHeight
}
function openChat(c){
 $('#stepBudget').value=c?.budget||8
 current=c;$('#menu').setAttribute('aria-expanded','false');document.body.classList.remove('toggle');$('#alert').textContent='';render();pick(c?.skill||'')
}
$('#new').onclick=()=>openChat()
box.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('form').requestSubmit()}}
// Save the question before dispatch; after navigation only look up the same job.
let watching = false
let pollTimer
let inFlight = false
function displayState(value){
 waiting=value
 $('#send').disabled=value
}
function pendingTurn(){
 for(const c of chats){
  const t=c.turns.find(t=>t.job && !t.answer && !t.error)
  if(t)return {c,t}
 }
}
function finish(c,t,data){
 if(data.state==='done')Object.assign(t,data.result)
 else {
  t.error=data.detail||'研究未完成'
  if(current===c&&!box.value)box.value=t.question
 }
 delete t.job
 delete t.progress
 save()
 displayState(false)
 watching=false
 render()
}
async function follow(){
 clearTimeout(pollTimer)
 if(inFlight)return
 const pending=pendingTurn()
 if(!pending){displayState(false);watching=false;return}
 const {c,t}=pending
 displayState(true)
 inFlight=true
 const job=t.job
 const url='/api/chat/jobs/'+job.id+'?generation='+encodeURIComponent(job.generation)
 try{
  let r
  if(!job.ack && Date.now()-job.created<120000){
    const history=c.turns.slice(0,c.turns.indexOf(t)).filter(x=>x.answer).slice(-4)
      .map(x=>({question:x.question,answer:x.answer.slice(0,64000)}))
    const body=JSON.stringify({question:t.question,history,skill:t.skill??c.skill??'',max_steps:t.budget||8})
    r=await fetch(url,{method:'PUT',headers:{'Content-Type':'application/json','X-Workspace':'research'},
      body,keepalive:new Blob([body]).size<60000,signal:AbortSignal.timeout(15000)})
  }else{
    r=await fetch(url,{signal:AbortSignal.timeout(15000)})
  }
  const data=await r.json()
  if(!r.ok){
    if(r.status>=500)throw Error('retry')
    if(r.status===410)delete info.instance
    if(r.status===404)data.detail='任务未送达或结果已过期。请确认后重新发送。'
    finish(c,t,{detail:typeof data.detail==='string'?data.detail:'请检查输入内容。'})
    return
  }
  if(data.state!=='running'){finish(c,t,data);return}
  if(!job.ack){job.ack=true;save()}
  if(t.progress!==data.progress){
    t.progress=data.progress
    if(current===c)render()
  }
 }catch{
  if(!t.progress){
    t.progress='连接暂时中断，正在自动重连。无需重复发送。'
    if(current===c)render()
  }
 }finally{
  inFlight=false
  if(t.job)pollTimer=setTimeout(follow,t.progress?4000:1500)
 }
}
function resume(){
 const pending=pendingTurn()
 if(!pending)return
 if(!watching){
  current=pending.c
  watching=true
  render()
 }
 follow()
}
window.addEventListener('pageshow',resume)
window.addEventListener('online',resume)
document.addEventListener('visibilitychange',()=>{if(!document.hidden)resume()})
$('form').onsubmit=async e=>{
 e.preventDefault()
 const question=box.value.trim()
 if(!question||waiting)return
 displayState(true)
 $('#alert').textContent=''
 if(!info.instance){
  try{
   info=await (await fetch('/api/info',{signal:AbortSignal.timeout(10000)})).json()
   if(!info.instance)throw Error()
  }catch{
   $('#alert').textContent='无法连接研究服务，请确认工作台已启动后重试。'
   displayState(false)
   return
  }
 }
 if(info.chat_default!=='react'){
  $('#alert').textContent='当前服务仍在运行旧版聊天流程，请重启服务后刷新。'
  displayState(false)
  return
 }
 if(!current){current={title:question.slice(0,48),turns:[]};chats.unshift(current)}
 current.skill=skill.value
 current.budget=Number($("#stepBudget").value)
 const t={question,skill:current.skill,budget:current.budget,job:{id:crypto.randomUUID(),generation:info.instance,created:Date.now()}}
 current.turns.push(t)
 if(!save()){
   current.turns.pop()
   if(!current.turns.length){chats.shift();current=null}
   displayState(false)
   return
 }
 box.value=''
 watching=true
 render()
 follow()
}
render()
resume()
fetch('/api/info').then(r=>r.json()).then(data=>{
 info=data;$('#model').textContent=data.model;$('#model').classList.toggle('ready',data.ready)
 for(let id of Object.keys(data.skills))skill.add(new Option(skillLabel(id),id))
 if(current?.skill && !skill.value){skill.value=current.skill;updateBudget()}
 if(!data.ready)$('#alert').textContent='模型密钥未配置，请查看工作台设置。'
}).catch(()=>$('#model').textContent='连接失败')
