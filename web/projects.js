const $=s=>document.querySelector(s)
const pane=$('#overview'), picker=$('#picker'), dialog=$('dialog'), form=$('form')
function el(parent,tag,text='',style=''){
  const obj=document.createElement(tag)
  obj.textContent=text
  obj.className=style
  parent.append(obj)
  return obj
}
function button(parent,label,click){
  const b=el(parent,'button',label)
  b.type='button'
  b.onclick=click
  return b
}
async function request(path='',method='GET',body){
  const r=await fetch('/api/projects'+path,{method,headers:{'Content-Type':'application/json','X-Workspace':'research'},body:JSON.stringify(body)})
  const data=await r.json()
  if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'请检查填写的内容')
  return data
}
function showError(err){$(dialog.open?'form [role=alert]':'main [role=alert]').textContent=err.message}
function editor(title,fields,save){
  $('#fields').replaceChildren()
  $('form [role=alert]').textContent=''
  $('strong').textContent=title
  for(const [name,label,type,value='',limit=16000] of fields){
    const group=el($('#fields'),'label',label)
    const input=el(group,Array.isArray(type)?'select':type)
    input.name=name
    input.required=!['goal','paper_id'].includes(name)
    if(Array.isArray(type)){
      if(name==='paper_id')input.add(new Option('不关联',''))
      for(const o of type)input.add(new Option('#'+o.id+' '+o.title,o.id))
    }else{input.value=value;input.maxLength=limit}
  }
  form.onsubmit=async e=>{
    e.preventDefault()
    $('#save').disabled=true
    try{
      const id=await save(Object.fromEntries(new FormData(form)))
      dialog.close()
      await load(id)
    }catch(err){showError(err)}
    finally{$('#save').disabled=false}
  }
  dialog.showModal()
}
$('#close').onclick=()=>dialog.close()
function editProject(p){
  editor(p?'编辑项目':'新建项目',[
    ['name','项目名称','input',p?.name,100],['goal','研究目标','textarea',p?.goal,2000]
  ],async data=>(await request(p?'/'+p.id:'',p?'PUT':'POST',p?{...data,version:p.version}:data)).id)
}
$('#create').onclick=()=>editProject()
function group(title,items,empty,draw,action,fn){
  const block=el(pane,'div','','block')
  const head=el(block,'div','','head')
  el(head,'h2',title+' · '+items.length)
  if(fn)button(head,action,fn)
  if(!items.length)el(block,'small',empty)
  for(const item of items)draw(el(block,'div','','row'),item)
  return block
}
function render(p){
  const base='/'+p.id
  function entry(kind,title,extra=[]){
    editor(title,[['content','内容','textarea'],...extra],async data=>{
      if('paper_id' in data)data.paper_id=Number(data.paper_id)||null
      await request(base+'/entries','POST',{kind,...data})
      return p.id
    })
  }
  el(pane,'div','PROJECT  /  '+p.id,'kicker')
  el(pane,'h1',p.name)
  el(pane,'p',p.goal||'添加研究目标，记录希望解决的问题。')
  button(pane,'编辑项目',()=>editProject(p))
  el(pane,'a','实验记录 ↗').href='/?project='+p.id
  el(pane,'a','从日报收录论文 ↗').href='/papers?project='+p.id
  group('项目论文',p.papers,'在论文日报中点击「加入项目」。',(row,item)=>{
    el(row,'h3',item.title)
    const id=item.arxiv+'v'+item.version
    el(row,'a','arXiv · '+id+' ↗').href='https://arxiv.org/abs/'+id
    const d=el(row,'details')
    el(d,'summary','查看摘要')
    el(d,'p',item.abstract)
  })
  group('研究假设',p.hypotheses,'提出一个可以通过实验验证的假设。',(row,h)=>{
    el(row,'p',h.content)
    const path=base+'/hypotheses/'+h.id+'/experiments/'
    const ids=p.links.filter(x=>x.hypothesis_id===h.id).map(x=>x.experiment_id)
    for(const experiment of p.experiments.filter(x=>ids.includes(x.id))){
      el(row,'small','#'+experiment.id+' '+experiment.title+' · '+experiment.status)
      button(row,'解除关联 #'+experiment.id,async()=>{
        try{await request(path+experiment.id,'DELETE');await load(p.id)}catch(e){showError(e)}
      })
    }
    const options=p.experiments.filter(x=>!ids.includes(x.id))
    if(options.length)button(row,'关联实验',()=>editor('关联实验',[['eid','实验',options]],async data=>{
      await request(path+data.eid,'POST')
      return p.id
    }))
  },'＋ 新假设',()=>entry('hypotheses','添加研究假设'))
  group('实验',p.experiments,'从上方「实验记录」进入并新建实验。',(row,e)=>{
    el(row,'b','#'+e.id+' '+e.title+' · '+e.status)
    if(e.metrics)el(row,'p',e.metrics)
  })
  group('科研笔记',p.notes,'随手记录论文观点和研究思路。',(row,n)=>{
    el(row,'p',n.content)
    if(n.paper_id)el(row,'small',p.papers.find(x=>x.id===n.paper_id)?.title)
  },'＋ 笔记',()=>entry('notes','科研笔记',[['paper_id','关联论文',p.papers]]))
  group('项目记忆',p.memories,'只保存你确认的结论和来源。内容不会自动发送给模型。',(row,m)=>{
    el(row,'p',m.content);el(row,'small','来源 · '+m.source)
  },'＋ 记忆',()=>entry('memories','添加项目记忆',[['source','来源','input','',500]]))
  group('对话归档',p.conversations,'在工作台的对话回答下点击「归档到项目」。',(row,c)=>{
    const d=el(row,'details')
    el(d,'summary',c.title)
    for(const t of c.turns){el(d,'b',t.question);el(d,'p',t.answer)}
  })
  group('研究报告',p.runs,'运行 python main_graph.py "研究问题" --project-id '+p.id+' 归档结果。',(row,r)=>{
    const d=el(row,'details')
    el(d,'summary',r.topic+' · '+r.findings.length+' 条证据')
    el(d,'p',r.content)
    for(const f of r.findings){el(d,'small',f.source);el(d,'p',f.content)}
  })
}
let generation=0
async function load(id){
  const seq=++generation
  const all=await request()
  const project=all.find(x=>x.id===Number(id))||all[0]
  const detail=project&&await request('/'+project.id)
  if(seq!==generation)return
  $('#list').replaceChildren();picker.replaceChildren();pane.replaceChildren()
  $('main [role=alert]').textContent=''
  for(const item of all){
    picker.add(new Option(item.name,item.id))
    const b=button($('#list'),item.name,()=>load(item.id).catch(showError))
    b.classList.toggle('active',item.id===project.id)
    if(item.id===project.id)b.setAttribute('aria-current','true')
    el(b,'small',item.papers+' 篇论文 · '+item.experiments+' 项实验')
  }
  picker.hidden=!project
  if(!project){el(pane,'h1','科研项目');el(pane,'p','新建第一个项目，把论文、实验、笔记与研究报告放在一起。');return}
  picker.value=project.id
  history.replaceState(null,'','/projects?id='+project.id)
  render(detail)
  $('main').scrollTop=0
  $('#list .active')?.scrollIntoView({block:'nearest'})
}
picker.onchange=()=>load(picker.value).catch(showError)
load(new URLSearchParams(location.search).get('id')).catch(showError)
