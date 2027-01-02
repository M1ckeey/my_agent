"""Run from the repository root. Publish only the files explicitly listed here."""
from pathlib import Path
import json
from eval.build_replay import data, out

web=Path("web")
def read(p):
    return p.read_text(encoding="utf8").strip()

index=read(web/"index.html")
cover=index.split('<section id="home">',1)[1].split('</section>',1)[0].replace('/static/','')
nav=''.join(f'<a href="#{k}">{v}</a>' for k,v in zip(
    ['home','chat','tasks','projects','papers','memory','lab'],
    ['工作台','对话','运行','科研项目','论文日报','记忆','实验记录']))
css='\n'.join(read(web/(name+'.css')) for name in ('style','desk','notebook')).replace('/static/','')
samples=[data[k] for k in ('D001','D002','D003')]
for t in samples:
    assert t['scoped']['passed']
    json.loads(t['scoped']['answer'])
page=read(Path("demo/page.html")).replace('__CSS__',css).replace('__NAV__',nav).replace('__COVER__',cover)
page=page.replace('__CASES__',json.dumps(samples,ensure_ascii=False).replace('<','\\u003c')).replace('__JS__',read(Path('demo/app.js')))
dest=Path('playground-site')
dest.mkdir(exist_ok=True)
(dest/'index.html').write_text(page,encoding='utf8')
(dest/'replay.html').write_bytes((out/'index.html').read_bytes())
for name in ['mark.svg','weave.svg']:
    (dest/name).write_bytes((web/name).read_bytes())
(dest/'.nojekyll').write_bytes(b'')
