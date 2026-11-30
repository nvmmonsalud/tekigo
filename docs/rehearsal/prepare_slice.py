"""Select ten intake IDs without changing official text or paths."""
import json
from pathlib import Path
from app.contracts import validate_slice
root=Path('docs/rehearsal')
s=json.loads(Path('data/spec/rehearsal-v4.0.json').read_text())
ids=['0200501','0200154','0200155','0200156','0200157','0200158','0200504','0200262','0200263','0200264']
rows=[r for r in s['requirements'] if r['id'] in ids]
assert len(rows)==10
# No fabricated legal parameters: this business has no reference oracle yet.
sl={'count':len(rows),'counts':{'build':len(rows),'forbidden':0,'audit':0},
    'build_sections':list(dict.fromkeys(r['path'][1] for r in rows)),
    'items':[{'id':r['id'],'role':'build','law_params':[],'path':r['path']} for r in rows]}
validate_slice(sl)
(root/'slice.json').write_text(json.dumps(sl,ensure_ascii=False,indent=1)+'\n')
s['requirements']=rows;s['count']=len(rows)
# Explicit target release date, read from the workbook's revision sheet, not execution date.
s['as_of']='2026-08-31'
(root/'spec-slice.json').write_text(json.dumps(s,ensure_ascii=False,indent=1)+'\n')
for r in rows: print(r['id'],r['source_rows'],r['path'],r['class']['general'])
