(()=>{
  const lab = document.querySelector('#lab')
  const find = selector => lab.querySelector(selector)
  const editor = find('#editor'), form = find('form')
  const project = find('#projectFilter'), status = find('#statusFilter')
  const search = find('[type=search]'), compare = find('#compare')
  const selected = new Set()
  let records = [], editing, dirty = false
  const today = () => {
    const d = new Date()
    return new Date(d - d.getTimezoneOffset()*60000).toISOString().slice(0,10)
  }
  async function api(method='GET', item, data) {
    const suffix = item ? '/'+item.id+'?version='+item.version : ''
    const r = await fetch('/api/experiments'+suffix, {
      method, headers:{'X-Workspace':'research','Content-Type':'application/json'},
      body:JSON.stringify(data)
    })
    if (!r.ok) {
      const error = await r.json().catch(()=>({}))
      throw Error(typeof error.detail==='string'?error.detail:'请检查输入和本地服务，操作未完成。')
    }
    return r.json()
  }
  function count() {
    compare.disabled = selected.size<2
    compare.textContent = '对比实验 ('+selected.size+'/4)'
  }
  function draw() {
    const list = find('#runs')
    list.replaceChildren()
    const query = search.value.trim().toLowerCase()
    const matches = records.filter(r=>(!project.value||r.project===project.value)
      &&(!status.value||r.status===status.value)
      &&Object.values(r).join(' ').toLowerCase().includes(query))
    find('#count').textContent = matches.length+' 条记录 · 勾选 2 至 4 条对比'
    if(!matches.length) {
      const empty = node(list,'div')
      empty.className='empty'
      node(empty,'b',records.length?'没有匹配的实验':'还没有实验记录')
      node(empty,'p',records.length?'试试其他关键词或筛选条件。':'记录第一组参数和结果，为后续实验保留基线。')
      node(empty,'button',records.length?'清除筛选':'＋ 新建实验').onclick=records.length?reset:()=>edit()
    }
    for(const r of matches) {
      const row=node(list,'div')
      row.className='run'
      const check=node(row,'input')
      check.type='checkbox'
      check.checked=selected.has(r.id)
      check.setAttribute('aria-label','选择 '+r.title)
      check.onchange=()=>{
        if(check.checked && selected.size>=4){
          check.checked=false
          find('#notice').textContent='最多可同时对比四条记录。'
          return
        }
        find('#notice').textContent=''
        if(check.checked)selected.add(r.id)
        else selected.delete(r.id)
        count()
      }
      const btn=node(row,'button')
      const title=node(btn,'div')
      node(title,'b',r.title)
      node(title,'small',r.project+'  ·  '+r.day+'  ·  #'+r.id)
      node(btn,'span',r.status)
      if(r.metrics)node(btn,'small',r.metrics.split('\n').slice(0,3).join('   ·   '))
      btn.onclick=()=>edit(r)
    }
    count()
  }
  function reset(){
    project.value=status.value=search.value=''
    selected.clear()
    draw()
  }
  let projectList=[]
  function refresh(){
    records.sort((a,b)=>b.day.localeCompare(a.day)||b.id-a.id)
    const previous=project.value
    const projects=find('#projects')
    projects.replaceChildren()
    project.replaceChildren(new Option('全部项目',''))
    for(const name of new Set([...projectList.map(p=>p.name), ...records.map(r=>r.project)])){
      project.add(new Option(name,name))
      projects.append(new Option(name,name))
    }
    project.value=previous
    if(project.selectedIndex<0)project.selectedIndex=0
    draw()
  }
  const body = form.elements.namedItem('document')
  const preview = find('#docPreview'), toggle = find('#previewDoc')
  const push = find('#publishDoc'), cloud = find('#cloudStatus'), remote = find('#openDoc')
  const formData = () => Object.fromEntries(new FormData(form))
  function writing(){
    preview.hidden=true
    body.hidden=false
    find('#docbar').hidden=false
    toggle.textContent='预览'
  }
  toggle.onclick=async()=>{
    if(!preview.hidden){writing();return}
    const data=formData()
    data.project=data.project.trim()||'预览'
    data.title=data.title.trim()||'预览'
    data.day=data.day||today()
    try{
      const r=await fetch('/api/experiments/preview',{method:'POST',headers:{
        'X-Workspace':'research','Content-Type':'application/json'},body:JSON.stringify(data)})
      if(!r.ok)throw Error('预览失败，请检查输入。')
      preview.innerHTML=(await r.json()).html||'正文为空'
      for(const a of preview.querySelectorAll('a')){a.target='_blank';a.rel='noreferrer'}
      body.hidden=true
      find('#docbar').hidden=true
      preview.hidden=false
      toggle.textContent='继续编辑'
    }catch(e){find('[role=alert]').textContent=e.message}
  }
  const formats={
    heading:['\n## ','小节标题','\n'],bold:['**','重点','**'],list:['\n- ','列表项','\n'],
    todo:['\n- [ ] ','后续任务','\n'],code:['\n```\n','粘贴代码','\n```\n'],
    table:['\n| 方法 | 指标 | 备注 |\n| --- | --- | --- |\n| ','Baseline',' |  |  |\n'],
    template:['\n## 研究假设\n','待验证的问题','\n\n## 环境与版本\n- 数据集：\n- Git commit：\n- 随机种子：\n\n## 运行命令\n```bash\n\n```\n\n## 实验观察\n\n## 下一步\n- [ ] 复核结果\n']
  }
  find('#docbar').onclick=e=>{
    const type=e.target.closest('button')?.dataset.format
    if(!type)return
    const [before,placeholder,after]=formats[type]
    const start=body.selectionStart, end=body.selectionEnd
    const text=body.value.slice(start,end)||placeholder
    if(body.value.length+before.length+text.length+after.length-(end-start)>64000)return
    body.setRangeText(before+text+after,start,end)
    body.focus()
    body.setSelectionRange(start+before.length,start+before.length+text.length)
    body.dispatchEvent(new Event('input',{bubbles:true}))
  }
  find('#downloadDoc').onclick=()=>{
    const v=formData()
    const content=['# '+(v.title||'实验记录'),v.project+' · '+v.day+' · '+v.status,
      '## 实验设置',v.setup,'## 参数',v.parameters,'## 结果指标',v.metrics,v.document,
      '## 结论与后续计划',v.notes].join('\n\n')
    const a=document.createElement('a')
    a.href=URL.createObjectURL(new Blob([content],{type:'text/markdown;charset=utf-8'}))
    a.download=(v.title||'实验记录').replace(/[\\/:*?"<>|]/g,'_')+'.md'
    a.click()
    setTimeout(()=>URL.revokeObjectURL(a.href),2000)
  }
  function showCloud(data,r){
    if(editing!==r)return
    remote.hidden=!data.document
    if(data.document)remote.href='https://www.feishu.cn/docx/'+encodeURIComponent(data.document)
    push.disabled=!data.configured||data.published>=r.version
    push.textContent=data.document?'追加至飞书':'同步到飞书'
    cloud.textContent=!data.configured?'未连接。请在 .env 配置 FEISHU_APP_ID、FEISHU_APP_SECRET 和 FEISHU_FOLDER_TOKEN 后重启。':
      data.published?'已同步 v'+data.published+' · 本地 v'+r.version:'首次同步将在指定文件夹创建文档。'
  }
  async function loadCloud(r){
    writing()
    remote.hidden=true
    push.disabled=true
    push.textContent='同步到飞书'
    cloud.textContent=r?'正在检查配置…':'先保存实验，再打开记录即可同步。'
    if(!r)return
    try{showCloud(await (await fetch('/api/experiments/'+r.id+'/feishu')).json(),r)}
    catch{cloud.textContent='无法检查飞书配置。'}
  }
  push.onclick=async()=>{
    const r=editing
    if(!r||dirty){cloud.textContent='请先保存变更，再打开记录进行同步。';return}
    if(!confirm('将本实验 v'+r.version+' 的全部字段发送到飞书，目标目录成员可能可见。后续版本将追加到文末，确认继续？'))return
    push.disabled=true
    cloud.textContent='正在同步…'
    try{
      const resp=await fetch('/api/experiments/'+r.id+'/feishu?version='+r.version,
        {method:'POST',headers:{'X-Workspace':'research'}})
      const result=await resp.json()
      if(!resp.ok)throw Error(result.detail)
      showCloud(result,r)
    }catch(e){if(r===editing){cloud.textContent=e.message;push.disabled=false}}
  }
  function edit(r,copy=false){
    editing=copy?null:r
    const values=copy?{...r,title:(r.title.slice(0,150)+' · 副本'),day:today(),status:'计划中',metrics:'',notes:'',document:''}
      :r||{day:today(),project:project.value,status:'计划中'}
    for(const field of form.elements)if(field.name)field.value=values[field.name]||''
    find('#removeRun').hidden=find('#clone').hidden=!editing
    find('#editor strong').textContent=editing?'编辑实验 #'+r.id:'新建实验'
    find('[role=alert]').textContent=''
    loadCloud(editing)
    dirty=copy
    if(!editor.open)editor.showModal()
    editor.scrollTop=0
    form.elements.namedItem('title').focus()
  }
  form.oninput=()=>dirty=true
  editor.oncancel=e=>{if(dirty&&!confirm('放弃未保存的修改？'))e.preventDefault()}
  find('#editor .close').onclick=()=>{if(!dirty||confirm('放弃未保存的修改？'))editor.close()}
  find('#clone').onclick=()=>edit(Object.fromEntries(new FormData(form)),true)
  async function commit(method){
    const data=Object.fromEntries(new FormData(form))
    if(method!=='DELETE'&&(!data.title.trim()||!data.project.trim())){
      find('[role=alert]').textContent='请填写实验名称和项目。'
      return
    }
    const buttons=form.querySelectorAll('button')
    buttons.forEach(b=>b.disabled=true)
    try{
      const result=await api(method,editing,method==='DELETE'?undefined:data)
      if(editing)records=records.filter(r=>r.id!==editing.id)
      if(method!=='DELETE')records.push({...data,...result,title:data.title.trim(),project:data.project.trim()})
      dirty=false
      editor.close()
      reset()
      refresh()
      find('#notice').textContent=method==='DELETE'?'实验记录已删除':'已保存实验 #'+result.id
    }catch(e){find('[role=alert]').textContent=e.message}
    finally{buttons.forEach(b=>b.disabled=false)}
  }
  form.onsubmit=e=>{e.preventDefault();commit(editing?'PUT':'POST')}
  find('#removeRun').onclick=()=>{if(confirm('仅删除本地记录，不会删除飞书文档。确认删除「'+editing.title+'」？'))commit('DELETE')}
  function fields(text){
    const map=new Map()
    for(const line of text.split('\n').filter(l=>l.trim())){
      const parts=line.match(/^([^=：:]+)[=：:](.*)$/)
      const key=parts?parts[1].trim():'其他'
      map.set(key,[map.get(key),parts?parts[2].trim():line].filter(Boolean).join('\n'))
    }
    return map
  }
  compare.onclick=()=>{
    const items=records.filter(r=>selected.has(r.id))
    const matrix=find('#matrix')
    matrix.replaceChildren()
    const table=node(matrix,'table')
    function row(label,values){
      const tr=node(table,'tr')
      node(tr,'th',label)
      for(const v of values)node(tr,'td',v||'—')
    }
    row('实验',items.map(r=>r.title+' #'+r.id))
    row('项目 / 日期',items.map(r=>r.project+'\n'+r.day+' · '+r.status))
    for(const [key,label] of [['metrics','指标'],['parameters','参数']]){
      const maps=items.map(r=>fields(r[key]))
      for(const k of new Set(maps.flatMap(m=>[...m.keys()])))row(label+' · '+k,maps.map(m=>m.get(k)))
    }
    row('实验设置',items.map(r=>r.setup))
    row('结论',items.map(r=>r.notes))
    find('#comparison').showModal()
  }
  find('#comparison .close').onclick=()=>find('#comparison').close()
  for(const el of [project,status,search])el.oninput=()=>{selected.clear();draw()}
  find('#addRun').onclick=()=>edit()
  const nav=document.querySelector('#experiments')
  function closeLab(){
    document.body.classList.remove('in-lab')
    lab.hidden=true
    nav.classList.remove('active')
    render()
  }
  lab.addEventListener('closelab',closeLab)
  for(const id of ['new','history','skills'])document.getElementById(id).addEventListener('click',()=>{
    if(!lab.hidden)closeLab()
  },true)
  nav.onclick=async()=>{
    document.body.classList.remove('toggle')
    document.body.classList.add('in-lab')
    nav.classList.add('active')
    lab.hidden=false
    selected.clear()
    find('#notice').textContent='正在读取实验记录…'
    find('#addRun').disabled=true
    find('#runs').replaceChildren()
    try{
      const response=await fetch('/api/projects')
      if(response.ok)projectList=await response.json()
      records=await api()
      refresh()
      const active=projectList.find(p=>p.id===Number(new URLSearchParams(location.search).get('project')))
      if(active){project.value=active.name;draw()}
      find('#notice').textContent=''
    }catch(e){find('#notice').textContent=e.message}
    finally{find('#addRun').disabled=false}
  }
  if(new URLSearchParams(location.search).has('project')||new URLSearchParams(location.search).has('lab'))nav.click()
})()
