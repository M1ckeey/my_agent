const $=s=>document.querySelector(s)
let items=[],current=null,filter=location.hash.slice(1)||'active'
const labels={active:'已生效',pending:'待确认',archived:'已归档'}
function node(parent,tag,text){
 const el=document.createElement(tag)
 el.textContent=text
 parent.append(el)
 return el
}
function edit(item){
 current=item
 $('#content').value=item?.content||''
 $('#kind').value=item?.kind||'core'
 $('#save').textContent=item?.status==='pending'?'确认并启用':item?.status==='archived'?'恢复并启用':'保存记忆'
 $('#reset').hidden=!item
 if(item)$('#content').focus()
}
async function request(method='GET',suffix='',data){
 $('#error').textContent=''
 try{
  const res=await fetch('/api/memory'+suffix,{method,headers:{'Content-Type':'application/json','X-Workspace':'research'},
    body:data?JSON.stringify(data):undefined})
  const body=await res.json()
  if(!res.ok)throw Error(typeof body.detail==='string'?body.detail:'请检查输入内容。')
  items=body.entries
  $('#path').textContent='PostgreSQL'
  const used=items.filter(x=>x.status==='active'&&x.kind==='core').reduce((a,x)=>a+[...x.content].length,0)
  $('#usage').textContent='核心记忆 '+used+' / '+body.limit+' 字'
  if(method!=='GET'){
   if(data?.status==='active')filter='active'
   edit(null)
  }
  render()
 }catch(e){$('#error').textContent=e.message}
}
function render(){
 const tabs=$('#tabs'),list=$('#entries')
 tabs.replaceChildren()
 list.replaceChildren()
 for(const [k,v] of Object.entries(labels)){
  const button=node(tabs,'button',v+' '+items.filter(x=>x.status===k).length)
  button.setAttribute('aria-pressed',String(k===filter))
  button.onclick=()=>{filter=k;history.replaceState(null,'','#'+k);render()}
 }
 const q=$('#search').value.toLowerCase().trim()
 for(const item of items.filter(i=>i.status===filter&&i.content.toLowerCase().includes(q))){
  const card=node(list,'div','')
  card.className='record'
  const top=node(card,'div','')
  top.className='row'
  node(top,'b',item.kind==='core'?'核心记忆':'按需召回')
  node(top,'span',new Date(item.updated_at).toLocaleString('zh-CN')+' · v'+item.version)
  node(card,'h3',item.content)
  const actions=node(card,'div','')
  actions.className='row'
  if(item.source_run_id)node(actions,'a','来源 · '+item.source_run_id.slice(0,8)).href='/tasks#runs/'+item.source_run_id
  const buttons=node(actions,'div','')
  buttons.className='row'
  node(buttons,'button',item.status==='active'?'编辑':item.status==='pending'?'审核':'恢复').onclick=()=>edit(item)
  if(item.status==='active')node(buttons,'button','归档').onclick=()=>request('PUT','/'+item.id,{...item,status:'archived'})
  node(buttons,'button',item.status==='pending'?'忽略':'删除').onclick=()=>{
   if(confirm('删除这条记忆？已保存的对话和检查点不受影响。'))request('DELETE','/'+item.id+'?version='+item.version)
  }
 }
 if(!list.childElementCount)node(list,'p',q?'没有匹配的记忆。':'暂无'+labels[filter]+'的记忆。')
}
$('#reset').onclick=()=>edit(null)
$('#search').oninput=render
$('form').onsubmit=e=>{
 e.preventDefault()
 request(current?'PUT':'POST',current?'/'+current.id:'',{content:$('#content').value,kind:$('#kind').value,
  status:'active',version:current?.version||0})
}
request()
