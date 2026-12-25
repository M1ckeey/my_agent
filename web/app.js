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
const labels={'paper-reading':'论文精读','literature-review':'文献综述'}
function save(){try{localStorage.setItem('zhiyan.v1',JSON.stringify(chats))}catch{$('#alert').textContent='本地空间不足，新对话暂未保存。'}}
function pick(id,text=''){
 if(waiting)return
 skill.value=id;box.value=text;box.focus()
}
for(const [i,title,desc,id,text] of [
 ['papers','文献综述','梳理领域进展与研究空白','literature-review','请围绕以下主题检索论文，按技术路线对比并给出来源：'],
 ['book','论文精读','拆解方法、实验与局限','paper-reading','请分析这篇论文的核心贡献、实验设计和局限：'],
 ['search','文库检索','从个人文库中查找论文','','请通过 MCP 检索我的个人文库，列出与以下关键词匹配的论文及链接：']]){
 let b=node($('#cards'),'button');node(b,'i').innerHTML=icon(i);node(b,'b',title);node(b,'small',desc)
 b.onclick=()=>{if(!id&&!info.servers?.length)return $('#mcp').click();pick(id,text)}
}
function show(title,text){
 $('body > dialog .heading strong').textContent=title;$('#details').textContent=text;modal.showModal()
}
$('body > dialog .heading button').onclick=()=>modal.close()
$('#menu').onclick=$('#shade').onclick=()=>document.body.classList.toggle('toggle')
$('#skills').onclick=()=>{
 show('科研技能','选择流程后，在输入框中补充研究问题。')
 for(let [id,desc] of Object.entries(info.skills||{})){
  node($('#details'),'button',(labels[id]||id)+'\n'+desc).onclick=()=>{modal.close();document.body.classList.remove('toggle');pick(id)}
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
 show('工作台设置','模型　'+(info.model||'未知')+'\n密钥　'+(info.ready?'已配置':'未配置')+'\n在 .env 修改 LLM_MODEL、LLM_API_KEY 和 LLM_BASE_URL 后重启。\n\n对话默认保存在此浏览器。手动归档的副本保存在项目库，清除历史不会删除归档。追问会附带最近 4 轮，最多 12000 字符。')
 node($('#details'),'button','清除所有本地对话').onclick=()=>{if(!waiting&&confirm('确认清除全部对话？')){chats=[];save();modal.close();openChat()}}
}
function render(){
 let list=$('#history');list.replaceChildren()
 if(!chats.length)node(list,'p','暂无历史对话')
 for(let c of chats){
  let b=node(list,'button');node(b,'span',c.title);b.classList.toggle('active',c===current);b.onclick=()=>openChat(c)
 }
 $('#title').textContent=current?.title||'科研工作台'
 $('#home').hidden=!!current
 let area=$('#thread');area.hidden=!current;area.replaceChildren()
 for(let t of current?.turns||[]){
  let a=node(area,'article');node(a,'div',t.question);node(a,'b','Loomind')
  if(!t.answer){node(a,'p',t.error||'正在研究，请稍候…');continue}
  let body=node(a,'div');body.innerHTML=t.rendered
  body.querySelectorAll('a').forEach(l=>{l.target='_blank';l.rel='noopener noreferrer'})
  let d=node(a,'details');node(d,'summary',t.tools.length+' 次工具调用 · '+t.sources.length+' 条来源 · '+t.tokens+' tokens')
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
 if(waiting)return
 current=c;document.body.classList.remove('toggle');$('#alert').textContent='';render();pick(c?.skill||'')
}
$('#new').onclick=()=>openChat()
box.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('form').requestSubmit()}}
$('form').onsubmit=async e=>{
 e.preventDefault()
 let question=box.value.trim()
 if(!question||waiting)return
 waiting=true;$('#send').disabled=true;$('#alert').textContent=''
 if(!current){current={title:question.slice(0,48),turns:[]};chats.unshift(current)}
 current.skill=skill.value
 let history=current.turns.filter(t=>t.answer).slice(-4).map(t=>({question:t.question,answer:t.answer.slice(0,64000)}))
 let t={question};current.turns.push(t);box.value='';render()
 try{
  let r=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace':'research'},body:JSON.stringify({question,history,skill:skill.value})})
  let data=await r.json()
  if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'请求格式不正确')
  Object.assign(t,data)
 }catch(err){t.error=err.message;if(!box.value)box.value=question}
 finally{waiting=false;$('#send').disabled=false;save();render();box.focus()}
}
render()
fetch('/api/info').then(r=>r.json()).then(data=>{
 info=data;$('#model').textContent=data.model;$('#model').classList.toggle('ready',data.ready)
 for(let id of Object.keys(data.skills))skill.add(new Option(labels[id]||id,id))
 if(!data.ready)$('#alert').textContent='模型密钥未配置，请查看工作台设置。'
}).catch(()=>$('#model').textContent='连接失败')
