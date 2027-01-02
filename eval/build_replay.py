from pathlib import Path
import json
e=json.loads(Path("eval/budget100-evidence.json").read_text(encoding="utf8"))
data={}
for line in Path("eval/fixtures/budget100/dataset.jsonl").read_text(encoding="utf8").splitlines():
    t=json.loads(line)
    key=t["id"]
    data[key]={k:t[k] for k in ("query","kind","excerpt","gold")}
    data[key].update(e["trials"][key])
assert len(data)==100
out=Path("replay")
out.mkdir(exist_ok=True)
html=Path("eval/replay.html").read_text(encoding="utf8")
(out/"index.html").write_text(html.replace("__ART__",Path("web/weave.svg").read_text(encoding="utf8")).replace("__DATA__",json.dumps(data,ensure_ascii=False).replace("<","\\u003c")),encoding="utf8")
