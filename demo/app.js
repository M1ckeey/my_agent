const $=s=>document.querySelector(s), esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const papers=[
 ['HAMT','2110.13309','历史记忆如何帮助导航？','HAMT 先编码单张图像，再处理全景内的空间关系，最后建模历史全景之间的时间联系。','缩短历史窗口后，长路径任务的成功率是否下降？'],
 ['NavGPT','2305.16986','把导航过程拆成可以解释的子目标','NavGPT 利用语言模型分解指令、识别地标并追踪进度。论文指出，零样本 R2R 表现仍落后于训练过的模型。','遇到错误地标后，重新规划能否减少回退次数？'],
 ['NaVILA','2412.04453','让四足机器人听懂导航指令','NaVILA 生成带有空间信息的中层语言动作，再由视觉运动控制策略执行。','不同动作步幅是否会影响狭窄环境中的碰撞率？']]
const samples=['核查实验与论文的加权得分','筛选延迟符合要求的实验批次','对比各批次的相对性能提升']
const blank=()=>({projects:[{title:'VLN · 长程导航',text:'研究历史记忆对导航决策的影响。',refs:[0]}],lab:[{title:'历史窗口 8 步',project:0,text:'R2R 验证集 · 固定随机种子',value:62.3},{title:'历史窗口 16 步',project:0,text:'R2R 验证集 · 同一模型',value:65.1}],memory:[{title:'研究兴趣',text:'视觉语言导航、历史记忆与长程规划'}],chats:[]})
const key='loom.playground.v1'
let db=blank()
try{db=JSON.parse(localStorage.getItem(key))||db}catch{}
function save(){try{localStorage.setItem(key,JSON.stringify(db))}catch{$('#notice').textContent='浏览器禁止存储，当前修改仅本页有效。'}}
let pid=0,cid=0,timer,route
const main=$('main'),home=main.innerHTML
const btn=(text,action,cls='')=>'<button class="'+cls+'" data-do="'+action+'">'+esc(text)+'</button>'
const link=i=>'<a target="_blank" rel="noopener" href="https://arxiv.org/abs/'+papers[i][1]+'">'+papers[i][0]+' ↗</a>'
const options=()=>db.projects.map((p,i)=>'<option value="'+i+'" '+(i===pid?'selected':'')+'>'+esc(p.title)+'</option>').join('')
const panel=(title,content)=>'<div class="sheet"><h2>'+esc(title)+'</h2>'+content+'</div>'
const sampleButtons=()=>samples.map((q,i)=>btn(q,'ask:'+i)).join('')
const wrap=(tag,title,body)=>'<div class="room"><small>'+tag+'</small><h1>'+title+'</h1>'+body+'</div>'
function go(page){if(location.hash==='#'+page)render();else location.hash=page}
function choose(i){pid=i;render()}
function start(title,steps,answer,kind='示例导读',meta=''){
 db.chats.unshift({title,steps,answer,kind,meta,pos:0,running:true});cid=0;save();go('chat')
}
function audit(i){
 const t=cases[i],r=t.scoped,a=JSON.parse(r.answer)
 start(samples[i],r.tools.map(([tool,args])=>[tool,args]),'实验侧比论文侧'+(a.delta<0?'低':'高')+Math.abs(a.delta)+' 个百分点。引用论文第 '+a.lines.join('、')+' 行。\n\n模型原始回答\n'+r.answer,'真实模型记录 · 合成核查任务',t.query+'\n\n'+t.excerpt+'\n'+r.seconds+' 秒 · '+r.usage.reduce((n,x)=>n+x[2],0)+' Token')
}
function read(i){
 const [name,id,title,text,question]=papers[i]
 start('精读 '+name,[['定位论文','arXiv '+id],['阅读摘要',text]],title+'\n\n'+text+'\n\n可验证的问题：'+question+'\nhttps://arxiv.org/abs/'+id,'论文精读 · 预设导读')
}
function survey(deep){
 start(deep?'深度研究 · VLN 的决策链':'文献综述 · 视觉语言导航',papers.map(p=>[p[0]+' · '+p[1],p[3]]),
 '三篇论文分别关注不同层次。HAMT 组织历史观察，NavGPT 将导航目标拆成可解释的步骤，NaVILA 把中层指令交给机器人控制策略。'+(deep?'\n\n实验建议：固定场景和路径，分别改变历史窗口与动作步幅，分组比较成功率、回退次数和碰撞率。':''),'示例流程 · 预设导读')
}
function query(q){
 q=q.trim();if(!q)return
 const i=samples.indexOf(q);if(i>=0)return audit(i)
 const words=q.toLowerCase().match(/[a-z0-9]+|[\u4e00-\u9fff]+/g)||[]
 const terms=words.flatMap(w=>w.match(/^[a-z0-9]+$/)||w.length<3?[w]:Array.from({length:w.length-1},(_,i)=>w.slice(i,i+2)))
 const all=[...papers.map(p=>p.join(' ')),...['memory','lab','projects'].flatMap(k=>db[k].map(x=>x.title+' '+x.text+' '+(x.value??'')))]
 const matches=all.filter(x=>terms.some(w=>x.toLowerCase().includes(w)))
 start(q,[['本地检索','论文、记忆、项目与实验记录']],matches.join('\n\n')||'没有匹配的资料。试试「历史记忆」或「HAMT」，也可以点击下方示例体验真实模型回答。','本地关键词检索 · 未调用模型')
}
function composer(){return '<form class="compose"><textarea required maxlength="1000" aria-label="研究问题" placeholder="输入关键词检索本地资料，或选择示例任务"></textarea><div class="actions">'+btn('科研技能','skills')+'<button class="primary" type="submit">发送 ↗</button></div></form>'}
function runView(c,i){
 const done=c.pos>=c.steps.length
 return '<div class="trace"><small>'+esc(c.kind)+'</small><h2>'+esc(c.title)+'</h2>'+
 (c.meta?'<details><summary>原题、论文与用量</summary><pre>'+esc(c.meta)+'</pre></details>':'')+
 c.steps.slice(0,c.pos).map(([a,b])=>'<details><summary>✓ '+esc(a)+'</summary><pre>'+esc(b)+'</pre></details>').join('')+
 (done?'<p class="answer">'+esc(c.answer)+'</p><div class="actions">'+btn('存入记忆','keep:'+i)+btn('写实验手记','note:'+i)+'</div>':
 '<div class="actions"><progress value="'+c.pos+'" max="'+c.steps.length+'"></progress>'+btn(c.running?'暂停':'继续','toggle:'+i)+'</div>')+'</div>'
}
function library(k,title,tag){
 const rows=db[k]
 return wrap(tag,title,'<div class="actions">'+btn('＋ 新建'+title,'edit:'+k+':-1','primary')+(k==='lab'?btn('对比实验','compare'):'')+'</div><div class="grid">'+rows.map((x,i)=>panel(x.title,'<p>'+esc(x.text)+'</p>'+(k==='lab'?'<strong>'+esc(db.projects[x.project]?.title)+' · 成功率 '+x.value+'%</strong>':'')+'<div class="actions">'+btn('编辑','edit:'+k+':'+i)+btn('删除','delete:'+k+':'+i)+'</div>')).join('')+'</div>')
}
function render(){
 route=location.hash.slice(1)||'home'
 document.querySelectorAll('nav a').forEach(a=>a.getAttribute('href')==='#'+route?a.setAttribute('aria-current','page'):a.removeAttribute('aria-current'))
 main.innerHTML=''
 if(route==='home'){
 main.innerHTML=home
 $('#myProjects').innerHTML=db.projects.slice(0,2).map((p,i)=>btn(p.title,'project:'+i)).join('')
 $('#headlines').innerHTML=btn(papers[0][2],'read:0')
 }else if(route==='chat'){
 main.innerHTML='<div class="split"><div class="rail">'+btn('＋ 新对话','new','primary')+db.chats.map((c,i)=>btn(c.title,'chat:'+i,i===cid?'picked':'')).join('')+'</div><div class="conversation"><div id="current">'+(db.chats[cid]?runView(db.chats[cid],cid):'<div class="chatWelcome"><h2>今天想研究什么？</h2><p>选择示例，或检索这台浏览器里的研究资料。</p></div>')+'</div><div class="choices">'+sampleButtons()+'</div>'+composer()+'</div></div>'
 }else if(route==='tasks'){
 main.innerHTML=wrap('RUN LOG','运行','<p>演示进度可暂停、刷新后继续。不会调用真实服务。</p>'+(db.chats.map((c,i)=>panel(c.title,'<div class="actions">'+btn('查看对话','chat:'+i)+(c.pos<c.steps.length?btn(c.running?'暂停':'继续','toggle:'+i):'已完成')+'</div><progress max="'+c.steps.length+'" value="'+c.pos+'"></progress>')).join('')||btn('开始一次实验核查','ask:0','primary')))
 }else if(route==='projects'){
 const p=db.projects[pid]
 main.innerHTML='<div class="split"><div class="rail">'+btn('＋ 新建项目','edit:projects:-1','primary')+db.projects.map((x,i)=>btn(x.title,'project:'+i,i===pid?'picked':'')).join('')+'</div>'+wrap('PROJECT FILES',esc(p.title),'<p>'+esc(p.text)+'</p><div class="actions">'+btn('编辑','edit:projects:'+pid)+btn('添加论文','papers')+btn('新建实验','edit:lab:-1')+'</div>'+db.lab.map((x,i)=>x.project===pid?btn(x.title+' · '+x.value+'%','edit:lab:'+i):'').join('')+p.refs.map(i=>panel(papers[i][0],link(i)+btn('精读','read:'+i)+btn('移出项目','unlink:'+i))).join(''))+'</div>'
 }else if(route==='papers'){
 main.innerHTML=wrap('DAILY REVIEW　/　VLN','论文日报 · 经典选读','<p>静态精选 · 根据公开摘要编写，非实时更新</p><div class="actions">收藏到项目 <select id="project">'+options()+'</select>'+btn('生成综述','survey','primary')+'</div>'+papers.map(([n,id,t,text],i)=>panel(n+' · '+t,'<p>'+text+'</p><div class="actions">'+link(i)+btn('论文精读','read:'+i)+btn(db.projects[pid].refs.includes(i)?'已收藏 · 查看项目':'加入项目','add:'+i)+'</div>')).join(''))
 }else if(route==='memory')main.innerHTML=library('memory','记忆','MEMORY ARCHIVE')
 else if(route==='lab')main.innerHTML=library('lab','实验记录','LAB JOURNAL')
 else return go('home')
 main.scrollTop=0
}
function dialog(title,html){
 $('#box').innerHTML='<div class="actions"><h2>'+esc(title)+'</h2>'+btn('关闭 ×','close')+'</div>'+html
 if(!$('#box').open)$('#box').showModal()
}
function edit(k,i,seed={}){
 const x=db[k][i]||seed
 dialog('编辑'+({lab:'实验记录',projects:'科研项目',memory:'记忆'}[k]),'<form id="editor"><label>标题<input name="title" required maxlength="100" value="'+esc(x.title)+'"></label><label>正文<textarea name="text" required>'+esc(x.text)+'</textarea></label>'+(k==='lab'?'<label>成功率 (%)<input required type="number" name="value" step="any" min="0" max="100" value="'+esc(x.value)+'"></label>':'')+'<button class="primary">保存</button></form>')
 $('#editor').onsubmit=e=>{
 e.preventDefault();let row=Object.fromEntries(new FormData(e.target))
 if(k==='lab')row.project=x.project??pid
 if(k==='projects'){row.refs=x.refs||[];pid=i<0?db[k].length:i}
 if(i<0)db[k].push(row);else db[k][i]=row
 save();$('#box').close();go(k)
 }
}

function compare(){
 if(db.lab.length<2)return dialog('对比实验','请先保存至少两组实验。')
 const list=db.lab.map((x,i)=>'<option value="'+i+'">'+esc(x.title)+' · '+x.value+'%</option>').join('')
 dialog('成功率对比','<label>基准<select id="left">'+list+'</select></label><label>对照<select id="right">'+list+'</select></label><h2 id="delta"></h2>')
 $('#right').value=1
 const calc=()=>$('#delta').textContent='对照 − 基准 = '+(db.lab[$('#right').value].value-db.lab[$('#left').value].value).toFixed(2)+' 个百分点'
 $('#left').onchange=$('#right').onchange=calc;calc()
}
document.addEventListener('click',e=>{
 const node=e.target.closest('[data-do]');if(!node)return
 e.preventDefault()
 const [a,b,n]=node.dataset.do.split(':'),i=Number(b)
 $('#box').close()
 switch(a){
 case 'chat':cid=i;go('chat');break
 case 'new':cid=-1;go('chat');break
 case 'project':pid=i;go('projects');break
 case 'papers':go('papers');break
 case 'read':read(i);break
 case 'ask':audit(i);break
 case 'skills':dialog('科研技能 · 示例任务','<div class="stack">'+btn('文献综述 · VLN','survey')+btn('论文精读 · HAMT','read:0')+btn('深度研究 · 导航决策链','deep')+sampleButtons()+'</div>');break
 case 'survey':case 'deep':survey(a==='deep');break
 case 'edit':edit(b,Number(n));break
 case 'note':edit('lab',-1,{title:db.chats[i].title,text:db.chats[i].answer});break
 case 'keep':db.memory.push({title:db.chats[i].title,text:db.chats[i].answer});save();go('memory');break
 case 'delete':if(confirm('删除这条本地记录？')){db[b].splice(Number(n),1);save();render()}break
 case 'compare':compare();break
 case 'add':if(!db.projects[pid].refs.includes(i))db.projects[pid].refs.push(i);save();go('projects');break
 case 'unlink':db.projects[pid].refs=db.projects[pid].refs.filter(x=>x!==i);save();render();break
 case 'toggle':db.chats[i].running=!db.chats[i].running;save();render();break
 case 'about':dialog('在线体验版','<p>在浏览器本地使用，无需登录。自由输入只搜索本地资料。示例核查按顺序展示历史模型调用，其他科研流程使用预设导读。暂停和恢复仅控制演示进度。Zotero、飞书和在线模型需本地部署。</p><div class="stack"><a href="replay.html">查看 200 条真实运行回放 ↗</a><a href="https://github.com/M1ckeey/my_agent">GitHub · 本地部署 ↗</a>'+btn('重置本机演示数据','reset')+'</div>');break
 case 'reset':if(confirm('清除你在本体验版新建的所有本地内容？')){db=blank();pid=cid=0;save();go('home')}break
 }
})
document.addEventListener('change',e=>{if(e.target.id==='project')choose(Number(e.target.value))})
document.addEventListener('submit',e=>{
 if(e.target.id==='editor')return
 e.preventDefault();query(e.target.querySelector('textarea').value)
})
document.addEventListener('keydown',e=>{if(e.target.closest('main textarea')&&e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();e.target.form.requestSubmit()}})
setInterval(()=>{
 let touched=false
 db.chats.forEach((c,i)=>{
 if(!c.running||c.pos>=c.steps.length)return
 c.pos++;if(c.pos===c.steps.length)c.running=false
 touched=true
 if(route==='chat'&&i===cid){
 const opened=[...document.querySelectorAll('#current details')].map(d=>d.open)
 $('#current').innerHTML=runView(c,i)
 const output=$('#current .answer')
 if(output&&!matchMedia('(prefers-reduced-motion: reduce)').matches){
  let n=0;output.textContent=''
  const stream=setInterval(()=>{n+=6;output.textContent=c.answer.slice(0,n);if(n>=c.answer.length||!output.isConnected)clearInterval(stream)},35)
 }
 document.querySelectorAll('#current details').forEach((d,j)=>d.open=!!opened[j])
 }
 })
 if(touched){save();if(route==='tasks')render()}
},1600)
window.onhashchange=render
render()
