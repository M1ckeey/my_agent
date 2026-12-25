const $=q=>document.querySelector(q)
const form=$('form'), dialog=$('dialog'), mobile=$('#mobile')
const add=(p,tag,s)=>{const e=document.createElement(tag);e.textContent=s||'';p.append(e);return e}
let state, selected, timer
async function api(url='',method='GET',data){
 const r=await fetch('/api/papers'+url,{method,headers:{'X-Workspace':'research','Content-Type':'application/json'},body:JSON.stringify(data)})
 const value=await r.json()
 if(!r.ok)throw Error(typeof value.detail==='string'?value.detail:'请检查关键词、时间和检查间隔。')
 return value
}
const fmt=t=>new Date(t*1000).toLocaleString('zh-CN',{hour12:false})
function link(el,url,text){
 const a=add(el,'a',text);a.href=url;a.target='_blank';a.rel='noreferrer'
}
async function openIssue(id){
 selected=Number(id)
 const d=await api('/'+id)
 if(selected!==Number(id))return
 const pane=$('#issue')
 pane.replaceChildren()
 mobile.value=id
 for(const b of document.querySelectorAll('#archive button'))b.classList.toggle('active',Number(b.dataset.id)===selected)
 const head=add(pane,'div')
 head.className='meta'
 add(head,'b',d.day+'　·　'+d.topic+'　·　'+d.papers.length+' 篇')
 link(head,'/api/papers/'+id+'?download_md=true','↓ 导出 Markdown')
 const intro=add(pane,'div')
 intro.className='digest'
 add(intro,'strong',d.summary?'中文导读 · 基于前 '+Math.min(10,d.papers.length)+' 篇摘要':d.papers.length?'原文摘录':'本期没有匹配的公告')
 const text=add(intro,'div')
 for(const part of d.summary.split(/(\*\*.+?\*\*|\[\d+\])/g)){
   if(part.startsWith('**'))add(text,'b',part.slice(2,-2))
   else if(/^\[\d+\]$/.test(part))add(text,'a',part).href='#p'+part.slice(1,-1)
   else text.append(part)
 }
 add(pane,'small',d.scope+'。请核对原文。')
 d.papers.forEach((p,i)=>{
  const el=add(pane,'article');el.className='card';el.id='p'+(i+1)
  const key=p.paper+'v'+p.version
  add(el,'small','['+(i+1)+']　'+p.kind+' · '+key+' · '+p.category+' · 首次提交 '+p.published)
  add(el,'h3',p.title)
  add(el,'small',p.authors.join(' / '))
  add(el,'p',p.excerpt)
  const det=add(el,'details')
  add(det,'summary','完整摘要')
  add(det,'p',p.abstract)
  link(el,'https://arxiv.org/abs/'+key,'arXiv ↗')
  link(el,'https://arxiv.org/pdf/'+key,'PDF ↗')
  const collect=add(el,'button','加入项目')
  collect.onclick=async()=>{
    collect.disabled=true
    try{
      const projects=await (await fetch('/api/projects')).json()
      if(!projects.length){link(el,'/projects','先新建项目');return}
      const picker=add(el,'select')
      picker.setAttribute('aria-label','选择科研项目')
      for(const project of projects)picker.add(new Option(project.name,project.id))
      const active=new URLSearchParams(location.search).get('project')
      if(projects.some(x=>String(x.id)===active))picker.value=active
      const ok=add(el,'button','确认收录')
      ok.onclick=async()=>{
        const pid=picker.value
        const response=await fetch('/api/projects/'+pid+'/papers/'+id+'/'+i,{method:'POST',headers:{'X-Workspace':'research'}})
        if(!response.ok){ok.textContent='收录失败，重试';return}
        picker.remove();ok.remove();collect.disabled=false
        link(el,'/projects?id='+pid,'已收录 · 查看项目')
      }
    }catch{collect.disabled=false;collect.textContent='重试'}
  }
  if(p.local_pdf)link(el,'/api/papers/'+id+'/pdf/'+i,'本地 PDF')
 })
 if(/^#p[0-9]+$/.test(location.hash)){
   document.getElementById(location.hash.slice(1))?.scrollIntoView({block:'center'})
   history.replaceState(null,'',location.pathname+location.search)
 }
}
async function refresh(force=false){
 clearTimeout(timer)
 try{
  const s=await api(), c=s.config
  const pending=s.running||(s.due&&s.due*1000<=Date.now())
  $('#status').textContent=[c.topic,pending?'正在检查公告和整理简报…':s.status,c.enabled?'下次检查 '+fmt(s.due):'自动检查已暂停'].filter(Boolean).join('　·　')
  $('#refresh').disabled=!!pending
  $('#options').disabled=!!pending
  const changed=force||!state||state.checked!==s.checked||state.issues.length!==s.issues.length
  state=s
  if(changed){
    $('#archive').replaceChildren();mobile.replaceChildren()
    for(const item of s.issues){
      const b=add($('#archive'),'button',item.day)
      add(b,'small',item.topic);b.dataset.id=item.id
      b.onclick=()=>openIssue(item.id)
      mobile.add(new Option(item.day+' · '+item.topic,item.id))
    }
    if(s.issues.length)await openIssue((force?s.issues.find(x=>x.topic===c.topic)?.id:selected)||s.issues[0].id)
    else $('#issue').textContent='在订阅设置中填写关键词，然后点击「立即检查」。'
  }
  timer=setTimeout(refresh,pending?3000:30000)
 }catch(e){$('#status').textContent=e.message;timer=setTimeout(refresh,10000)}
}
mobile.onchange=()=>openIssue(mobile.value)
$('#refresh').onclick=async()=>{
 $('#refresh').disabled=true
 try{await api('/check','POST');selected=null;await refresh(true)}
 catch(e){$('#status').textContent=e.message;$('#refresh').disabled=false}
}
$('#close').onclick=()=>dialog.close()
$('#options').onclick=()=>{
 const c=state.config
 for(const field of form.elements){
  if(field.type==='checkbox')field.checked=c[field.name]
  else if(field.name)field.value=c[field.name]??''
 }
 form.elements.clock.value=[c.hour,c.minute].map(n=>String(n).padStart(2,'0')).join(':')
 $('#folder').textContent='保存在 '+state.folder
 $('#error').textContent=''
 dialog.showModal()
}
form.onsubmit=async e=>{
 e.preventDefault()
 const data=Object.fromEntries(new FormData(form))
 ;[data.hour,data.minute]=data.clock.split(':').map(Number)
 delete data.clock
 for(const key of ['enabled','pdf','ai'])data[key]=form.elements[key].checked
 try{await api('','PUT',data);dialog.close();await refresh(true)}
 catch(e){$('#error').textContent=e.message}
}
refresh()
