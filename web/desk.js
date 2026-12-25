const drawer=open=>{
 document.body.classList.toggle('toggle',open)
 $('#menu').setAttribute('aria-expanded',String(open))
}
$('#menu').onclick=()=>drawer(true)
$('#shade').onclick=$('#dismiss').onclick=()=>drawer(false)
document.addEventListener('keydown',e=>{if(e.key==='Escape')drawer(false)})
$('#returnHome').onclick=$('#fresh').onclick=$('#deskHome').onclick=()=>{
 if(document.body.classList.contains('in-lab'))$('#backChat').click()
 if(current)openChat()
 drawer(false)
 $('main').scrollTop=0
}
$('#experiments').addEventListener('click',()=>{$('main').scrollTop=0})
async function localData(path){
 const r=await fetch(path)
 if(!r.ok)throw Error('请求失败')
 return r.json()
}
async function loadBrief(){
 const meta=$('#issueMeta')
 try{
  const index=await localData('/api/papers')
  const latest=index.issues[0]
  if(!latest){
   meta.textContent='还没有简报。'
   node(meta,'a','设置研究方向 ↗').href='/papers'
   return
  }
  const data=await localData('/api/papers/'+latest.id)
  meta.textContent=data.day+'　·　'+data.topic+'　·　'+data.papers.length+' 篇'
  if(!data.papers.length)node($('#headlines'),'p','本期没有匹配的论文，可在日报中回看往期。')
  data.papers.slice(0,3).forEach((paper,index)=>{
   const a=node($('#headlines'),'a')
   a.href='/papers#p'+(index+1)
   node(a,'span',String(index+1).padStart(2,'0'))
   node(a,'b',paper.title)
   node(a,'small',paper.category+'　·　'+paper.kind+'　·　v'+paper.version)
  })
 }catch{meta.textContent='暂时无法读取日报，请稍后再试。'}
}
async function loadShelf(){
 const shelf=$('#myProjects')
 try{
  const projects=await localData('/api/projects')
  for(const item of projects.slice(0,3)){
   const link=node(shelf,'a')
   link.href='/projects?id='+item.id
   link.append($('#projectNavIcon').content.cloneNode(true))
   node(link,'b',item.name)
   node(link,'small',item.papers+' 篇论文　·　'+item.experiments+' 项实验')
  }
  if(!projects.length)node(shelf,'a','＋ 创建第一个科研项目').href='/projects'
 }catch{node(shelf,'small','暂时无法读取项目。')}
}
loadBrief()
loadShelf()
